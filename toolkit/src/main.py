from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.discovery import router as discovery_router
from core.config import settings
from core.exceptions import register_exception_handlers
from core.logging import RequestIdMiddleware, configure_logging
from core.registry import registry
from tools.job_scraper.tool import scraper_tool

configure_logging()

# Adding a new tool later = one import above + one entry in this tuple.
TOOLS = (scraper_tool,)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for tool in TOOLS:
        await tool.start()
    yield
    for tool in TOOLS:
        await tool.stop()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)

app.include_router(discovery_router)

for tool in TOOLS:
    if registry.get(tool.metadata.slug) is None:
        registry.register(tool)
    app.include_router(
        tool.router,
        prefix=f"/tools/{tool.metadata.slug}",
        tags=[tool.metadata.name],
    )
