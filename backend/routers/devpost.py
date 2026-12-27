import csv
import io
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_session
from models.team import SponsorEntry, Team
from routers.venues import require_event
from schemas.venue import Name

router = APIRouter(prefix="/api/events/{event_id}/devpost", tags=["Devpost"])
MAX_BYTES = 30 * 1024 * 1024
HEADERS = {
    "title": ["Project Title", "Project Name"],
    "url": ["Submission Url", "Devpost URL", "Project URL"],
    "track": ["What Main Hack Princeton Track Are You Submitted For?", "Main Track"],
    "sponsor": ["Opt-In Prize", "Sponsor Track"],
    "description": ["About The Project", "Description"],
    "status": ["Project Status"],
}
Track = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def canonical_url(value: str) -> str:
    from urllib.parse import urlsplit

    try:
        url = urlsplit(value.strip())
    except ValueError:
        return ""
    host = url.hostname or ""
    if (url.scheme not in ("https", "http") or url.netloc.lower() != host
            or not (host == "devpost.com" or host.endswith(".devpost.com"))
            or not url.path.strip("/") or len(value) > 1500 or any(c.isspace() for c in value)):
        return ""
    return "https://" + host + url.path.rstrip("/")


def parse_csv(content: bytes, mapping: dict):
    if len(content) > MAX_BYTES:
        raise ValueError("CSV exceeds 30 MB")
    if b"\0" in content:
        raise ValueError("Upload a UTF-8 CSV file")
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    headers = [h.strip() for h in next(reader, [])]
    if not headers or len(headers) > 500:
        raise ValueError("Expected a CSV header with 1–500 columns")
    indices = {h.casefold(): i for i, h in enumerate(headers)}
    columns = {}
    for key, names in HEADERS.items():
        match = next((indices[n.casefold()] for n in names if n.casefold() in indices), None)
        columns[key] = mapping.get(key, match)
    used = [i for i in columns.values() if i is not None]
    preview = dict(headers=headers, columns=columns, projects=[], errors=[], skipped=0)
    errors = preview["errors"]
    if any(columns[k] is None for k in ("title", "url", "track")):
        errors.append("Map the project title, submission URL and main track columns.")
    if len(set(used)) != len(used) or any(type(i) is not int or not 0 <= i < len(headers) for i in used):
        errors.append("Select distinct columns for each field.")
    if errors:
        return preview

    projects = {}
    for line, row in enumerate(reader, 2):
        if not any(row):
            continue
        if line > 20001 or len(errors) >= 30:
            raise ValueError("Too many rows or errors. Check the column mapping and CSV format.")
        if len(row) != len(headers):
            errors.append(f"Row {line} has {len(row)} fields, expected {len(headers)}.")
            continue
        fields = {k: row[i].strip() if i is not None else "" for k, i in columns.items()}
        status = fields["status"].casefold()
        if status and status != "submitted" and not status.startswith("submitted ("):
            preview["skipped"] += 1
            continue
        url = canonical_url(fields["url"])
        if not url or not 1 <= len(fields["title"]) <= 100:
            errors.append(f"Row {line} needs a valid Devpost URL and title (1–100 characters).")
            continue
        project = projects.setdefault(url, dict(url=url, title=fields["title"], track="",
            sponsors=[], description="", row=line))
        for key in ("title", "track", "description"):
            value = fields[key]
            if value and project[key] and project[key] != value:
                errors.append(f"Rows {project['row']} and {line} disagree on {key}.")
            elif value:
                project[key] = value
        if fields["sponsor"] and fields["sponsor"] not in project["sponsors"]:
            project["sponsors"].append(fields["sponsor"])
    for project in projects.values():
        if not project["track"] or max(map(len, [project["track"], *project["sponsors"]])) > 500:
            errors.append(f"Row {project['row']} needs a main track and track names under 501 characters.")
    if not projects or len(projects) > 1000:
        errors.append("Expected 1–1,000 submitted projects.")
    preview["projects"] = list(projects.values())
    return preview


@router.post("/preview")
def preview(event_id: UUID, file: UploadFile, mapping: str = Form("{}"),
            session: Session = Depends(get_session)):
    import json

    require_event(session, event_id)
    try:
        columns = json.loads(mapping)
        if not isinstance(columns, dict):
            raise ValueError("Invalid mapping")
        return parse_csv(file.file.read(MAX_BYTES + 1), columns)
    except (ValueError, csv.Error) as exc:
        raise HTTPException(422, f"Check your UTF-8 CSV. {exc}") from exc


class Submission(BaseModel):
    url: str
    title: Name
    track: Track
    sponsors: list[Track]
    description: str | None = None
    team_id: UUID | None = None


@router.post("/import")
def save(event_id: UUID, projects: Annotated[list[Submission], Field(min_length=1, max_length=1000)],
         session: Session = Depends(get_session)):
    with session.begin():
        require_event(session, event_id, editing=True)
        teams = session.scalars(select(Team).where(Team.event_id == event_id)).all()
        last_number = max((t.team_number for t in teams), default=0)
        roster = {t.id: t for t in teams}
        urls = {t.devpost_url: t.id for t in teams if t.devpost_url}
        used = set()
        for p in sorted(projects, key=lambda project: project.url):
            url = canonical_url(p.url)
            if not url or url in used or any("\0" in v for v in
                    [url, p.title, p.track, p.description or "", *p.sponsors]):
                raise HTTPException(422, f"Invalid or repeated submission for {p.title}")
            used.add(url)
            if url in urls and urls[url] != p.team_id:
                raise HTTPException(409, f"{p.title} is already linked. Refresh the roster.")
            if p.team_id:
                team = roster.get(p.team_id)
                if not team or team.devpost_url not in (None, url):
                    raise HTTPException(409, f"Invalid or already linked team for {p.title}")
            else:
                last_number += 1
                team = Team(event_id=event_id, team_number=last_number)
                session.add(team)
            team.project_name = p.title
            team.devpost_url = url
            team.main_track = p.track
            if p.description:
                team.description = p.description
            existing = {entry.track for entry in team.entries}
            for sponsor in sorted(set(p.sponsors) - existing):
                team.entries.append(SponsorEntry(track=sponsor))
    return {"imported": len(projects)}
