from pydantic import BaseModel, Field


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    table: int = Field(gt=0)


class TeamResponse(BaseModel):
    id: int
    name: str
    table: int