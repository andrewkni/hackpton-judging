from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class NamedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class EventResponse(NamedInput):
    id: UUID
    join_code: str
    status: str
    max_batches_per_judge: int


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
