from fastapi import Depends, FastAPI

import perf
from auth import require_organizer
from dashboard_cache import invalidate_dashboard
from routers import devpost, export, judge_access, judges, live, organizers, practice, readiness, teams, venues

app = FastAPI(title="HackPrinceton Judging", dependencies=[Depends(invalidate_dashboard, scope="function")])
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


@app.get("/")
@app.head("/", include_in_schema=False)
async def root():
    return {"service": "HackPrinceton Judging API"}


@app.get("/health")
@app.head("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}
