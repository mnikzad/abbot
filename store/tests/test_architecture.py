import ast
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"


def _imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_core_does_not_import_repositories_or_api():
    for py in (SRC_ROOT / "core").rglob("*.py"):
        for mod in _imported_modules(py):
            assert not mod.startswith(("repositories", "api")), (
                f"{py} must not import {mod}"
            )


def test_domain_is_framework_and_db_agnostic():
    for py in (SRC_ROOT / "domain").rglob("*.py"):
        for mod in _imported_modules(py):
            assert not mod.startswith(("fastapi", "pydantic", "psycopg", "repositories", "api")), (
                f"{py} must not import {mod}"
            )


def test_repositories_do_not_import_api_or_fastapi():
    for py in (SRC_ROOT / "repositories").rglob("*.py"):
        for mod in _imported_modules(py):
            assert not mod.startswith(("api", "fastapi")), (
                f"{py} must not import {mod}"
            )
