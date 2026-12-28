"""Create or reset the single installation owner from a trusted terminal."""

import re
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import delete, select, text, true

from database import SessionLocal
from models.organizer import Organizer, OrganizerEvent, OrganizerSession
from models.venue import Event
from sqlalchemy.dialects.postgresql import insert
from organizer_security import PASSWORD_MAXIMUM, PASSWORD_MINIMUM, only_organizer_username, password_hash


def main():
    try:
        email = TypeAdapter(EmailStr).validate_python(input("Owner email: ").strip()).lower()
    except ValidationError as exc:
        raise SystemExit("Enter a valid email.") from exc
    username = only_organizer_username() or input("Owner username (optional): ").strip().lower()
    if username and not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]{2,31}", username):
        raise SystemExit("Use 3–32 letters, digits, underscores, periods or hyphens for the username.")
    password = getpass("Owner password: ")
    if not PASSWORD_MINIMUM <= len(password) <= PASSWORD_MAXIMUM:
        raise SystemExit(f"Use {PASSWORD_MINIMUM}–{PASSWORD_MAXIMUM} characters.")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords did not match.")

    hashed = password_hash(password)
    with SessionLocal.begin() as session:
        # Serialize bootstrap commands, including the first one when no owner row exists.
        session.execute(text("LOCK TABLE organizers IN SHARE ROW EXCLUSIVE MODE"))
        owner = session.scalar(select(Organizer).where(Organizer.is_owner))
        if owner and owner.email != email:
            raise SystemExit("An owner already exists. Use that account's email to reset its password.")
        if owner:
            owner.password_hash = hashed
            owner.failed_logins = 0
            owner.retry_after = None
            session.execute(delete(OrganizerSession).where(OrganizerSession.organizer_id == owner.id))
        else:
            owner = Organizer(email=email, password_hash=hashed, is_owner=True)
            session.add(owner)
            session.flush()
        if username:
            existing = session.scalar(select(Organizer.id).where(Organizer.username == username, Organizer.id != owner.id))
            if existing is not None:
                raise SystemExit("That username belongs to another account.")
            owner.username = username
        # Claim legacy events that were created before event ownership existed.
        legacy_events = select(Organizer.id, Event.id, true()).select_from(
            Organizer.__table__.join(Event.__table__, true())
        ).where(
            Organizer.id == owner.id,
            ~select(OrganizerEvent.event_id).where(OrganizerEvent.event_id == Event.id,
                                                   OrganizerEvent.owns_event).exists(),
        )
        session.execute(insert(OrganizerEvent).from_select(["organizer_id", "event_id", "owns_event"], legacy_events)
                        .on_conflict_do_update(index_elements=[OrganizerEvent.organizer_id, OrganizerEvent.event_id],
                                               set_={"owns_event": True}))
    print("Owner is ready. Sign in at /admin/setup with the password you entered.")


if __name__ == "__main__":
    main()
