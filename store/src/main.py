from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.health import router as health_router
from api.jobs import router as jobs_router
from api.profiles import router as profiles_router
from core.config import settings
from core.db import Database
from core.exceptions import register_exception_handlers
from core.logging import RequestIdMiddleware, configure_logging

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = Database()
    await db.open()
    app.state.db = db
    try:
        yield
    finally:
        await db.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)

app.include_router(health_router)
app.include_router(jobs_router)
app.include_router(profiles_router)
