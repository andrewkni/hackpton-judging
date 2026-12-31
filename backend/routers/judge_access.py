"""Issue in-person judge codes and exchange them for event-scoped sessions."""

import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from auth import app_origin, check_app_origin, require_organizer
from database import get_session
from models.judge import Judge, JudgeLoginLimit
from models.venue import Event
from organizer_security import token_digest
from perf import stage

router = APIRouter(prefix="/api/judge-access", tags=["Judge access"])
organizer_router = APIRouter(prefix="/api/events/{event_id}/judges",
                             dependencies=[Depends(require_organizer)], tags=["Judge access"])
JUDGE_COOKIE = "judge_session"
CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_LENGTH = 12
SESSION_TIME = timedelta(hours=12)
ATTEMPT_WINDOW = timedelta(minutes=5)
MAX_ATTEMPTS = 180  # Judges may share a campus IP and sign in together.


class RedeemCode(BaseModel):
    event_id: str = Field(min_length=1, max_length=32)
    code: str = Field(min_length=1, max_length=64)


def secure_transport(request: Request):
    origin = urlsplit(app_origin())
    check_app_origin(request)
    if origin.scheme != "https" and origin.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(503, "Use an HTTPS app address for judge access.")


def judge_session(session: Session, request: Request, event_id: UUID, now: datetime) -> Judge | None:
    query = judge_session_query(request, event_id, now)
    return session.scalar(query) if query is not None else None


def judge_session_query(request: Request, event_id: UUID, now: datetime):
    check_app_origin(request)
    token = request.cookies.get(JUDGE_COOKIE)
    if not token:
        return None
    return select(Judge).where(
        Judge.event_id == event_id, Judge.session_digest == token_digest(token),
        Judge.session_expires_at > now, Judge.checked_in,
    )


def revoke_judge_session(judge: Judge):
    judge.session_digest = judge.session_expires_at = None


def code_cipher() -> Fernet | None:
    try:
        return Fernet(os.environ["JUDGE_CODE_ENCRYPTION_KEY"])
    except (KeyError, ValueError):
        return None


def readable_code(judge: Judge, cipher: Fernet, now: datetime) -> str | None:
    if not judge.encrypted_code or (judge.code_expires_at and judge.code_expires_at <= now):
        return None
    try:
        return cipher.decrypt(judge.encrypted_code).decode("ascii")
    except (InvalidToken, UnicodeError):
        return None


def require_code_cipher() -> Fernet:
    cipher = code_cipher()
    if cipher is None:
        raise HTTPException(503, "Configure JUDGE_CODE_ENCRYPTION_KEY before issuing judge codes.")
    return cipher


def normalize_code(code: str) -> str:
    return "".join(code.upper().replace("-", "").split())


def has_usable_code(judge: Judge, cipher: Fernet | None, now: datetime) -> bool:
    code = readable_code(judge, cipher, now) if cipher else None
    normalized = normalize_code(code) if code else ""
    return len(normalized) == CODE_LENGTH and token_digest(normalized) == judge.code_digest


def prepare_code(judge: Judge, cipher: Fernet):
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    formatted = "-".join(code[i:i + 4] for i in range(0, CODE_LENGTH, 4))
    judge.code_digest = token_digest(code)
    judge.encrypted_code = cipher.encrypt(formatted.encode("ascii")).decode("ascii")
    judge.code_expires_at = None
    return {
        "judge_id": judge.id, "judge_name": judge.name,
        "code": formatted,
    }


def permit_attempt(session: Session, key: str, now: datetime):
    limit = JudgeLoginLimit
    session.execute(delete(limit).where(limit.expires_at <= now))
    statement = (
        insert(limit).values(key=key, count=1, expires_at=now + ATTEMPT_WINDOW)
        .on_conflict_do_update(index_elements=[limit.key],
            set_={"count": case((limit.expires_at <= now, 1), else_=limit.count + 1),
                  "expires_at": case((limit.expires_at <= now, now + ATTEMPT_WINDOW), else_=limit.expires_at)},
            where=or_(limit.expires_at <= now, limit.count < MAX_ATTEMPTS))
        .returning(limit.key)
    )
    return session.scalar(statement) is not None


@organizer_router.post("/{judge_id}/access-code")
def issue_code(event_id: UUID, judge_id: UUID, request: Request, response: Response,
               session: Session = Depends(get_session)):
    secure_transport(request)
    cipher = require_code_cipher()
    with session.begin():
        event = session.get(Event, event_id, with_for_update=True)
        judge = session.get(Judge, judge_id)
        if not event or event.archived or not judge or judge.event_id != event_id:
            raise HTTPException(404, "Judge not found in this event.")
        if event.status == "closed":
            raise HTTPException(409, "The event is closed.")
        revoke_judge_session(judge)
        result = {**prepare_code(judge, cipher), "event_id": event.join_code,
                  "entered_at_url": app_origin() + "/judge"}
    response.headers["Cache-Control"] = "no-store"
    return result


@organizer_router.post("/access-codes/generate")
def generate_codes(event_id: UUID, request: Request, response: Response,
                   session: Session = Depends(get_session)):
    secure_transport(request)
    cipher = require_code_cipher()
    now = datetime.now(timezone.utc)
    with session.begin():
        event = session.get(Event, event_id, with_for_update=True)
        if event is None or event.archived:
            raise HTTPException(404, "Event not found.")
        if event.status == "closed":
            raise HTTPException(409, "The event is closed.")
        roster = session.scalars(select(Judge).where(Judge.event_id == event_id)
                                 .order_by(Judge.name, Judge.id)).all()
        codes = []
        for judge in roster:
            if not judge.code_digest or (judge.code_expires_at and judge.code_expires_at <= now):
                codes.append(prepare_code(judge, cipher))
        result = {"event_id": event.join_code, "entered_at_url": app_origin() + "/judge",
                  "codes": codes, "skipped": len(roster) - len(codes)}
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/redeem")
def redeem_code(data: RedeemCode, request: Request, response: Response,
                session: Session = Depends(get_session)):
    secure_transport(request)
    now = datetime.now(timezone.utc)
    token = None
    event_id = None
    event_status = None
    needs_check_in = False
    join_code = "".join(data.event_id.upper().split())
    code = normalize_code(data.code)
    # Commit the attempt before waiting for any event or judge lock. Judges on
    # the same network share this counter, including failed sign-in attempts.
    with stage("login_limit"), session.begin():
        client = request.client.host if request.client else "unknown"
        if not permit_attempt(session, token_digest(client), now):
            raise HTTPException(429, "Too many sign-in attempts. Wait a few minutes and try again.")
    with session.begin():
        # Share the event lock with other sign-ins, but exclude closure and
        # roster changes. Serialize redemption of the same judge's code.
        with stage("login_event"):
            event = session.scalar(select(Event).where(Event.join_code == join_code).with_for_update(read=True))
        if event and not event.archived and event.status != "closed" and len(code) == CODE_LENGTH:
            now = datetime.now(timezone.utc)
            with stage("login_judge"):
                judge = session.scalar(select(Judge).where(Judge.event_id == event.id,
                    Judge.code_digest == token_digest(code),
                    or_(Judge.code_expires_at.is_(None), Judge.code_expires_at > now)).with_for_update())
            if judge and not judge.checked_in:
                needs_check_in = True
            elif judge:
                token = secrets.token_urlsafe(32)
                if judge.encrypted_code is None:
                    # Older, hash-only codes retain their original one-time behavior.
                    judge.code_digest = judge.code_expires_at = None
                judge.session_digest = token_digest(token)
                judge.session_expires_at = now + SESSION_TIME
                event_id = event.id
                event_status = event.status
    if needs_check_in:
        raise HTTPException(403, "Your code is ready. Ask the organizer to check you in, then try again.")
    if token is None:
        raise HTTPException(401, "That event ID or personal code is invalid or expired. Ask the organizer for help.")
    response.set_cookie(JUDGE_COOKIE, token, httponly=True, secure=app_origin().startswith("https://"),
                        samesite="strict", max_age=int(SESSION_TIME.total_seconds()), path="/api")
    return {"event_id": event_id, "event_status": event_status}


@router.post("/sign-out")
def sign_out(request: Request, response: Response, session: Session = Depends(get_session)):
    check_app_origin(request)
    token = request.cookies.get(JUDGE_COOKIE)
    if token:
        with session.begin():
            # Match the exact token so a delayed sign-out cannot revoke a replacement session.
            judge = session.scalar(select(Judge).where(Judge.session_digest == token_digest(token)).with_for_update())
            if judge:
                revoke_judge_session(judge)
    response.delete_cookie(JUDGE_COOKIE, path="/api", httponly=True,
                           secure=app_origin().startswith("https://"), samesite="strict")
    return {"signed_out": True}
