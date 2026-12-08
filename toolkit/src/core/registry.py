from tools.base import ToolBase


class ToolRegistry:
    """In-memory registry of exposed MCP-like tools."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolBase] = {}

    def register(self, tool: ToolBase) -> None:
        slug = tool.metadata.slug
        if slug in self._tools:
            raise ValueError(f"Tool with slug '{slug}' is already registered")
        self._tools[slug] = tool

    def get(self, slug: str) -> ToolBase | None:
        return self._tools.get(slug)

    def all(self) -> list[ToolBase]:
        return list(self._tools.values())

    def clear(self) -> None:
        self._tools.clear()


registry = ToolRegistry()
