from uuid import UUID

from pydantic import BaseModel, ConfigDict, PositiveInt

from schemas.venue import Name


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: UUID
    team_number: PositiveInt
    project_name: Name
    table_number: PositiveInt
    description: str | None = None


class TeamResponse(TeamCreate):
    id: UUID
    event_id: UUID
    building_id: UUID
    status: str
