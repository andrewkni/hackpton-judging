"""Authorize the installation owner's password session."""

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_session
from models.organizer import Organizer, OrganizerEvent, OrganizerSession
from organizer_security import ORGANIZER_COOKIE, only_organizer_username, token_digest


@dataclass(frozen=True)
class OrganizerAccess:
    account_id: UUID
    events: frozenset[UUID]


def app_origin():
    return os.getenv("APP_ORIGIN", "http://127.0.0.1:3000").rstrip("/")


def check_app_origin(request: Request):
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origin = request.headers.get("origin")
    if origin and origin != app_origin():
        raise HTTPException(403, "Open the app from its configured address.")


def require_organizer(request: Request, session: Session = Depends(get_session)) -> OrganizerAccess:
    check_app_origin(request)
    token = request.cookies.get(ORGANIZER_COOKIE)
    if not token:
        raise HTTPException(401, "Sign in as an organizer.")
    with session.begin():
        account = session.scalar(
            select(Organizer).join(OrganizerSession)
            .where(Organizer.is_owner, OrganizerSession.digest == token_digest(token),
                   OrganizerSession.expires_at > datetime.now(timezone.utc))
        )
        allowed = only_organizer_username()
        if account is None or (allowed and account.username != allowed):
            raise HTTPException(401, "Your organizer session expired. Sign in again.")
        events = frozenset(session.scalars(select(OrganizerEvent.event_id)
                                          .where(OrganizerEvent.organizer_id == account.id)))
        event_id = request.path_params.get("event_id")
        if event_id is not None and str(event_id) not in {str(event) for event in events}:
            raise HTTPException(403, "You do not have access to this event.")
        return OrganizerAccess(account.id, events)
