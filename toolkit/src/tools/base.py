from abc import ABC, abstractmethod
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel


class ToolMetadata(BaseModel):
    """Self-describing metadata exposed by GET /tools."""

    name: str
    slug: str
    version: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class ToolBase(ABC):
    """Contract every pluggable tool package implements."""

    metadata: ToolMetadata
    router: APIRouter

    @abstractmethod
    async def health(self) -> dict[str, Any]:
        """Return tool-level health information."""
        ...

    async def start(self) -> None:
        """Optional hook for tools that need startup initialization."""
        return

    async def stop(self) -> None:
        """Optional hook to cleanly shut down resources on app exit."""
        return
