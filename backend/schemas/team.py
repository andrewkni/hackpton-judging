from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from typing import Annotated
from pydantic import StringConstraints

from schemas.venue import Name


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_id: UUID
    project_name: Name
    main_track: str | None = None
    devpost_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] | None = None
    sponsors: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]] = Field(default_factory=list)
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
