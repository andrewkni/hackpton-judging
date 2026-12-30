from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class NamedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class EventSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    target_reviews_per_team: int | None = Field(default=None, strict=True, gt=0, le=2147483647)
    max_batches_per_judge: int | None = Field(default=None, strict=True, gt=0, le=2147483647)
    main_tracks: list[Name] = Field(default_factory=list, max_length=100)
    sponsor_tracks: list[Name] = Field(default_factory=list, max_length=100)


class EventResponse(NamedInput):
    archived: bool
    id: UUID
    join_code: str
    status: str
    max_batches_per_judge: int
    target_reviews_per_team: int
    main_tracks: list[str]
    sponsor_tracks: list[str]


class ArchiveSetting(BaseModel):
    archived: bool = Field(strict=True)


class BuildingResponse(NamedInput):
    id: UUID
    event_id: UUID


class RoomResponse(BuildingResponse):
    building_id: UUID


class TableLocation(BaseModel):
    room_id: UUID
    table_number: int


class TableMove(BaseModel):
    source_room: UUID
    destination_room: UUID
    tables: list[int]
