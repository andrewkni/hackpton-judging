from fastapi import FastAPI
from routers import teams

app = FastAPI()

app.include_router(teams.router)


@app.get("/hello")
def root():
    return {"message": "Hello HackPrinceton!"}