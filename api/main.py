from fastapi import FastAPI

from api.routes.datasets import router as datasets_router
from api.routes.metrics import router as metrics_router
from api.routes.prompts import router as prompts_router
from api.routes.results import router as results_router
from api.routes.runs import router as runs_router
from api.routes.schedules import router as schedules_router
from api.routes.tools import router as tools_router
from db.session import Base, engine

app = FastAPI(title="Evals Platform API")


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)


@app.get("/healthz")
def healthcheck() -> dict:
    return {"status": "ok"}


app.include_router(runs_router)
app.include_router(datasets_router)
app.include_router(results_router)
app.include_router(metrics_router)
app.include_router(tools_router)
app.include_router(prompts_router)
app.include_router(schedules_router)
