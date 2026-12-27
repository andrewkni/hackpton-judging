from fastapi import FastAPI

from routers import teams, venues

app = FastAPI(title="HackPrinceton Judging", description="Local development only. Authentication pending.")
app.include_router(venues.router)
app.include_router(teams.router)
