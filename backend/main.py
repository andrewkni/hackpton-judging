from fastapi import Depends, FastAPI

import perf
from auth import require_organizer
from routers import devpost, export, judge_access, judges, live, organizers, practice, readiness, teams, venues

app = FastAPI(title="HackPrinceton Judging")
for router in (venues.router, teams.router, devpost.router, judges.router, export.router):
    app.include_router(router, dependencies=[Depends(require_organizer)])
app.include_router(practice.router)
app.include_router(readiness.router)
app.include_router(live.router)
app.include_router(live.organizer_router)
app.include_router(organizers.router)
app.include_router(judge_access.router)
app.include_router(judge_access.organizer_router)

if perf.ENABLED:
    from database import SessionLocal, engine
    perf.install(app, engine, SessionLocal)
