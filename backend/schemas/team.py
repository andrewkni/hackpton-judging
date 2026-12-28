from uuid import UUID

from pydantic import BaseModel, ConfigDict, PositiveInt

from schemas.venue import Name


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: UUID
    project_name: Name
    main_track: str | None = None
    table_number: PositiveInt
    description: str | None = None


class TeamResponse(BaseModel):
    team_number: int
    project_name: str
    description: str | None
    table_number: int | None
    table_override: bool
    room_id: UUID | None
    id: UUID
    event_id: UUID
    building_id: UUID | None
    status: str
    devpost_url: str | None
    main_track: str | None
    sponsors: list[str]
