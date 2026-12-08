from __future__ import annotations

from collections.abc import Callable

from services.browser.base import BrowserEngine


class BrowserRegistry:
    """In-memory registry for browser engines under services/browser/."""

    def __init__(self) -> None:
        self._engines: dict[str, BrowserEngine] = {}

    def register(self, name: str, engine: BrowserEngine) -> None:
        if name in self._engines:
            raise ValueError(f"Browser engine '{name}' is already registered")
        self._engines[name] = engine

    def register_if_absent(
        self, name: str, factory: Callable[[], BrowserEngine]
    ) -> BrowserEngine:
        """Idempotently register an engine (safe to call from multiple Tool.start hooks)."""
        existing = self._engines.get(name)
        if existing is not None:
            return existing
        engine = factory()
        self._engines[name] = engine
        return engine

    def get(self, name: str) -> BrowserEngine | None:
        return self._engines.get(name)

    def names(self) -> list[str]:
        return list(self._engines.keys())

    def all(self) -> dict[str, BrowserEngine]:
        return dict(self._engines)

    def clear(self) -> None:
        self._engines.clear()


browser_registry = BrowserRegistry()
