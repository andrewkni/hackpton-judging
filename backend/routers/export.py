import re
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from database import get_session
from spreadsheet_export import build_workbook, read_snapshot

router = APIRouter(prefix="/api/events", tags=["Event backup"])


@router.get("/{event_id}/export.xlsx", response_class=Response)
def export_event(event_id: UUID, session: Session = Depends(get_session)):
    snapshot = read_snapshot(session, event_id)
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", snapshot.event.name).strip("-") or "Event"
    filename = f"{name}-Judging-{snapshot.created:%Y%m%d-%H%M%SZ}.xlsx"
    return Response(build_workbook(snapshot),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})
