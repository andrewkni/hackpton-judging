from fastapi import APIRouter, HTTPException
from schemas.team import TeamCreate, TeamResponse

router = APIRouter(prefix="/teams", tags=["Teams"])

teams = [
    {"id": 1, "name": "EcoTrack", "table": 12},
    {"id": 2, "name": "NeuralNotes", "table": 15},
    {"id": 3, "name": "CampusConnect", "table": 18},
]

@router.get("", response_model=list[TeamResponse])
def get_teams():
    return teams

@router.get("/{team_id}", response_model=TeamResponse)
def get_team(team_id: int):
    for team in teams:
        if team["id"] == team_id:
            return team
        
    raise HTTPException(status_code=404, detail="Team not found")

@router.post("", status_code=201, response_model=TeamResponse)
def create_team(team: TeamCreate):
    for t in teams:
        if t['table'] == team.table:
            raise HTTPException(status_code=409, detail="Table already occupied")
    
    new_team = {
        "id": max((t["id"] for t in teams), default=0) + 1,
        "name": team.name,
        "table": team.table
    }

    teams.append(new_team)

    return new_team

