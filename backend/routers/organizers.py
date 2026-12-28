import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from auth import app_origin, check_app_origin, require_organizer
from database import get_session
from models.organizer import Organizer, OrganizerSession
from organizer_security import ORGANIZER_COOKIE, PASSWORD_MAXIMUM, only_organizer_username, token_digest, verify_password

router = APIRouter(prefix="/api/organizer-accounts", tags=["Organizer accounts"])
SESSION_TIME = timedelta(hours=12)


class Login(BaseModel):
    identifier: str | None = Field(default=None, min_length=1, max_length=254)
    email: EmailStr | None = None  # Existing clients can still send the email field.
    password: str = Field(min_length=1, max_length=PASSWORD_MAXIMUM)

    @model_validator(mode="after")
    def require_identifier(self):
        if not (self.identifier or self.email):
            raise ValueError("Enter your username or email.")
        return self


def begin_session(session: Session, account_id: UUID, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    session.execute(delete(OrganizerSession).where(OrganizerSession.expires_at <= now))
    session.add(OrganizerSession(digest=token_digest(token), organizer_id=account_id,
                                 expires_at=now + SESSION_TIME))
    return token


def set_cookie(response: Response, token: str):
    response.set_cookie(ORGANIZER_COOKIE, token, httponly=True, secure=app_origin().startswith("https://"),
                        samesite="strict", max_age=int(SESSION_TIME.total_seconds()), path="/api")


def check_password_request(request: Request):
    check_app_origin(request)
    origin = urlsplit(app_origin())
    if origin.scheme != "https" and origin.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(503, "Use an HTTPS app address for organizer sign-in.")


@router.get("/session", dependencies=[Depends(require_organizer)])
def session_status(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"signed_in": True}


@router.post("/login")
def login(data: Login, request: Request, response: Response, session: Session = Depends(get_session)):
    check_password_request(request)
    now = datetime.now(timezone.utc)
    token = None
    identifier = (data.identifier or data.email or "").strip().lower()
    with session.begin():
        field = Organizer.email if "@" in identifier else Organizer.username
        account = session.scalar(select(Organizer).where(field == identifier).with_for_update())
        allowed = only_organizer_username()
        if not account or not account.is_owner or not account.password_hash or (allowed and account.username != allowed):
            raise HTTPException(401, "Username, email, or password is incorrect.")
        if account.retry_after:
            if account.retry_after > now:
                raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
            account.failed_logins = 0
            account.retry_after = None
        if verify_password(data.password, account.password_hash):
            account.failed_logins = 0
            token = begin_session(session, account.id, now)
        else:
            account.failed_logins += 1
            if account.failed_logins >= 5:
                account.retry_after = now + timedelta(minutes=15)
    if token is None:
        raise HTTPException(401, "Username, email, or password is incorrect.")
    set_cookie(response, token)
    return {"signed_in": True}


@router.post("/sign-out")
def sign_out(request: Request, response: Response, session: Session = Depends(get_session)):
    check_app_origin(request)
    token = request.cookies.get(ORGANIZER_COOKIE)
    if token:
        with session.begin():
            session.execute(delete(OrganizerSession).where(OrganizerSession.digest == token_digest(token)))
    response.delete_cookie(ORGANIZER_COOKIE, path="/api", httponly=True,
                           secure=app_origin().startswith("https://"), samesite="strict")
    return {"signed_out": True}
