import csv
import io
from datetime import datetime, timezone
from random import shuffle
from uuid import UUID
from typing_extensions import TypedDict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, EmailStr, ValidationError, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from database import get_session
from models.judge import Judge
from models.live import LiveBatch
from models.venue import Building, Room, VenueTable
from routers.venues import require_event
from routers.judge_access import code_cipher, has_usable_code, readable_code, revoke_judge_session, secure_transport
from schemas.venue import Name

router = APIRouter(prefix="/api/events/{event_id}/judges", tags=["Judges"])
MAX_CSV_MB = 50
MAX_CSV_BYTES = MAX_CSV_MB * 1024 * 1024
MAX_CSV_ROWS = 20_000
MAX_CSV_COLUMNS = 500
MAX_CSV_RECORD_CHARS = 256 * 1024


def read_csv_rows(stream: io.TextIOWrapper):
    # Count all physical lines in each CSV record, including quoted multiline fields.
    record_chars = 0

    def bounded_lines():
        nonlocal record_chars
        while True:
            remaining = MAX_CSV_RECORD_CHARS - record_chars
            line = stream.readline(remaining + 1)
            if not line:
                return
            record_chars += len(line)
            if record_chars > MAX_CSV_RECORD_CHARS:
                raise HTTPException(422, "A row in the judge CSV is too long.")
            yield line

    for row in csv.reader(bounded_lines(), strict=True):
        yield row
        record_chars = 0


class JudgeDetails(BaseModel):
    name: Name
    email: EmailStr | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return (value.strip().lower() or None) if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        if "\0" in value:
            raise ValueError("Name cannot contain null characters")
        return value


class JudgeInput(JudgeDetails):
    building_id: UUID | None = None
    checked_in: bool = False


class JudgeResponse(JudgeInput):
    id: UUID


class JudgeRosterEntry(JudgeResponse):
    personal_code: str | None = None


class JudgeChanges(TypedDict, total=False):
    name: Name
    email: str | None
    building_id: UUID | None
    checked_in: bool


def list_roster(session: Session, event_id: UUID):
    return session.scalars(
        select(Judge).where(Judge.event_id == event_id).order_by(Judge.name, Judge.id)
    ).all()


def save_details(session: Session, judge: Judge, data: JudgeInput):
    if data.building_id:
        building = session.get(Building, data.building_id)
        if building is None or building.event_id != judge.event_id:
            raise HTTPException(422, "Select a building from this event.")

    if data.email:
        existing = session.scalar(select(Judge).where(
            Judge.event_id == judge.event_id, Judge.email == data.email
        ))
        if existing and existing.id != judge.id:
            raise HTTPException(409, "That email is already on this event's judge roster.")

    judge.name = data.name
    judge.email = data.email
    judge.building_id = data.building_id
    if judge.checked_in and not data.checked_in:
        revoke_judge_session(judge)
    judge.checked_in = data.checked_in


@router.get("", response_model=list[JudgeRosterEntry])
def get_judges(event_id: UUID, request: Request, response: Response,
               session: Session = Depends(get_session)):
    event = require_event(session, event_id)
    response.headers["Cache-Control"] = "no-store"
    roster = list_roster(session, event_id)
    entries = [JudgeRosterEntry.model_validate(judge, from_attributes=True) for judge in roster]
    if event.status == "closed":
        return entries
    cipher = code_cipher()
    if cipher is not None and any(judge.encrypted_code for judge in roster):
        secure_transport(request)
        now = datetime.now(timezone.utc)
        for entry, judge in zip(entries, roster, strict=True):
            entry.personal_code = readable_code(judge, cipher, now)
    return entries


@router.delete("")
def delete_all_judges(event_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        result = session.execute(delete(Judge).where(Judge.event_id == event_id))
    return {"deleted": result.rowcount}


@router.post("", status_code=201, response_model=JudgeResponse)
def add_judge(event_id: UUID, data: JudgeInput, session: Session = Depends(get_session)):
    with session.begin():
        event = require_event(session, event_id, editing=True, allow_live=True)
        if event.status == "live" and data.checked_in:
            raise HTTPException(409, "Add the judge first, then assign a building and issue a code before check-in.")
        judge = Judge(event_id=event_id)
        save_details(session, judge, data)
        session.add(judge)
    return judge


@router.post("/import")
def import_judges(event_id: UUID, file: UploadFile, session: Session = Depends(get_session)):
    size = file.file.seek(0, io.SEEK_END)
    if size > MAX_CSV_BYTES:
        raise HTTPException(413, f"Judge CSV files must be {MAX_CSV_MB} MB or smaller.")
    file.file.seek(0)
    stream = io.TextIOWrapper(file.file, encoding="utf-8-sig", newline="")
    entries = []
    name_column = None
    email_column = None
    try:
        for record, row in enumerate(read_csv_rows(stream), start=1):
            if record > MAX_CSV_ROWS or len(row) > MAX_CSV_COLUMNS:
                raise HTTPException(422, "Use no more than 20,000 CSV rows and 500 columns.")
            if any("\0" in cell for cell in row):
                raise HTTPException(422, "Upload a UTF-8 judge CSV.")
            if name_column is None:
                headers = [cell.strip().casefold() for cell in row]
                name_header = next((name for name in ("judge name", "name") if name in headers), None)
                if name_header is not None:
                    name_column = headers.index(name_header)
                    email_header = next((name for name in ("email", "email address") if name in headers), None)
                    if email_header is not None:
                        email_column = headers.index(email_header)
                continue

            name = row[name_column] if name_column < len(row) else ""
            email = row[email_column] if email_column is not None and email_column < len(row) else ""
            if not name.strip() and not email.strip():
                continue
            try:
                entries.append(JudgeDetails(name=name, email=email))
            except ValidationError as exc:
                raise HTTPException(422, f"Row {record} needs a valid judge name and email (if provided).") from exc
    except (UnicodeError, csv.Error) as exc:
        raise HTTPException(422, "Could not read the judge CSV. Check its encoding and CSV formatting.") from exc
    finally:
        stream.detach()

    if name_column is None:
        raise HTTPException(422, "Include a Name or Judge Name column in the judge CSV.")
    if not entries:
        raise HTTPException(422, "No judges found in the CSV.")

    imported = 0
    with session.begin():
        require_event(session, event_id, editing=True)
        emails = set(session.scalars(
            select(Judge.email).where(Judge.event_id == event_id, Judge.email.is_not(None))
        ))
        for entry in entries:
            if entry.email in emails:
                continue
            if entry.email:
                emails.add(entry.email)
            session.add(Judge(event_id=event_id, name=entry.name, email=entry.email))
            imported += 1
    return {"imported": imported, "skipped": len(entries) - imported}


@router.post("/check-in-all", response_model=list[JudgeResponse])
def check_in_all(event_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        session.execute(
            update(Judge)
            .where(Judge.event_id == event_id, Judge.checked_in.is_(False))
            .values(checked_in=True)
        )
    return list_roster(session, event_id)


@router.post("/assign-buildings", response_model=list[JudgeResponse])
def assign_buildings(event_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        table_counts = session.execute(
            select(Room.building_id, func.count())
            .select_from(VenueTable)
            .join(VenueTable.room)
            .where(VenueTable.event_id == event_id)
            .group_by(Room.building_id)
        ).all()
        if not table_counts:
            raise HTTPException(409, "Map tables in step 2 before assigning buildings.")

        roster = list_roster(session, event_id)
        checked_in = [judge for judge in roster if judge.checked_in]
        if not checked_in:
            raise HTTPException(409, "Check in at least one judge before assigning buildings.")

        total_tables = sum(count for _, count in table_counts)
        shares = []
        for building_id, count in table_counts:
            seats, remainder = divmod(len(checked_in) * count, total_tables)
            shares.append((building_id, seats, remainder))

        # Fill the rounded-down shares, then give leftover judges to the largest remainders.
        remaining = len(checked_in) - sum(seats for _, seats, _ in shares)
        shuffle(shares)
        shares.sort(key=lambda share: share[2], reverse=True)
        shuffle(checked_in)
        judges = iter(checked_in)
        for index, (building_id, seats, _) in enumerate(shares):
            for _ in range(seats + (index < remaining)):
                next(judges).building_id = building_id
    return roster


@router.post("/save", response_model=list[JudgeResponse])
def save_roster(event_id: UUID, edits: dict[UUID, JudgeInput], session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        roster = {judge.id: judge for judge in list_roster(session, event_id)}
        if edits.keys() - roster.keys():
            raise HTTPException(404, "A judge was not found in this event.")

        # Release changed email addresses first so two rows can swap addresses.
        for judge_id, data in edits.items():
            if roster[judge_id].email != data.email:
                roster[judge_id].email = None
        session.flush()
        for judge_id, data in edits.items():
            save_details(session, roster[judge_id], data)
    return list(roster.values())


@router.post("/{judge_id}", response_model=JudgeResponse)
def edit_judge(event_id: UUID, judge_id: UUID, data: JudgeInput, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        judge = session.get(Judge, judge_id)
        if judge is None or judge.event_id != event_id:
            raise HTTPException(404, "Judge not found in this event.")
        save_details(session, judge, data)
    return judge


@router.patch("/{judge_id}", response_model=JudgeResponse)
def update_judge(event_id: UUID, judge_id: UUID, changes: JudgeChanges, session: Session = Depends(get_session)):
    with session.begin():
        event = require_event(session, event_id, editing=True, allow_live=True)
        judge = session.get(Judge, judge_id)
        if judge is None or judge.event_id != event_id:
            raise HTTPException(404, "Judge not found in this event.")
        try:
            current = JudgeInput.model_validate(judge, from_attributes=True)
            data = JudgeInput.model_validate({**current.model_dump(), **changes})
        except ValidationError as exc:
            raise HTTPException(422, exc.errors()[0]["msg"]) from exc
        if event.status == "live":
            if changes.keys() - {"building_id", "checked_in"}:
                raise HTTPException(409, "Only building and check-in changes are available during live judging.")
            if (judge.building_id, judge.checked_in) != (data.building_id, data.checked_in):
                if session.scalar(select(LiveBatch.id).where(
                    LiveBatch.judge_id == judge.id, LiveBatch.state == "active"
                )):
                    raise HTTPException(409, "Wait for this judge’s active batch to end before making changes.")
            if data.checked_in and not data.building_id:
                raise HTTPException(409, "Assign a building before checking in this judge.")
            if data.checked_in and not judge.checked_in and not has_usable_code(
                judge, code_cipher(), datetime.now(timezone.utc)
            ):
                raise HTTPException(409, "Issue a valid personal code before checking in this judge.")
        save_details(session, judge, data)
    return judge


@router.delete("/{judge_id}")
def delete_judge(event_id: UUID, judge_id: UUID, session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        judge = session.get(Judge, judge_id)
        if judge is None or judge.event_id != event_id:
            raise HTTPException(404, "Judge not found in this event.")
        session.delete(judge)
    return {"deleted": 1}
