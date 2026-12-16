from typing import Annotated

from fastapi import APIRouter, Depends

from api.deps import get_db
from api.schemas import HealthResponse
from core.db import Database
from core.exceptions import DatabaseUnavailableError

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(
    db: Annotated[Database, Depends(get_db)],
) -> HealthResponse:
    """Report service and database connectivity status."""
    if not await db.ping():
        raise DatabaseUnavailableError("PostgreSQL health check failed")
    return HealthResponse(status="ok", database="ok")
