from fastapi import FastAPI

from routers import devpost, judges, teams, venues

app = FastAPI(title="HackPrinceton Judging", description="Local development only. Authentication pending.")
app.include_router(venues.router)
app.include_router(teams.router)
app.include_router(devpost.router)
app.include_router(judges.router)
