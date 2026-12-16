from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.config import settings


class Database:
    """Async PostgreSQL connection pool manager for the store service."""

    def __init__(
        self,
        dsn: str | None = None,
        *,
        min_size: int | None = None,
        max_size: int | None = None,
    ) -> None:
        self._dsn = dsn or settings.resolved_database_url()
        self._min_size = settings.db_pool_min_size if min_size is None else min_size
        self._max_size = settings.db_pool_max_size if max_size is None else max_size
        self._pool: AsyncConnectionPool[AsyncConnection[dict[str, Any]]] | None = None

    async def open(self) -> None:
        """Initialize and open the connection pool."""
        if self._pool is not None:
            return
        pool: AsyncConnectionPool[AsyncConnection[dict[str, Any]]] = AsyncConnectionPool(
            conninfo=self._dsn,
            min_size=self._min_size,
            max_size=self._max_size,
            open=False,
            kwargs={"row_factory": dict_row},
        )
        await pool.open()
        self._pool = pool

    async def close(self) -> None:
        """Close the connection pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[AsyncConnection[dict[str, Any]]]:
        """Yield a pooled connection (auto-opening if not yet opened)."""
        if self._pool is None:
            await self.open()
        assert self._pool is not None
        async with self._pool.connection() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncConnection[dict[str, Any]]]:
        """Yield a pooled connection wrapped in an atomic database transaction."""
        async with self.connection() as conn:
            async with conn.transaction():
                yield conn

    async def ping(self) -> bool:
        """Return True if Postgres responds to a lightweight health query."""
        try:
            async with self.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()
            return True
        except Exception:
            return False
