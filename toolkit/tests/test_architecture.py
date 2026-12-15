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


def test_core_does_not_import_services_or_concrete_tools():
    for py in (SRC_ROOT / "core").rglob("*.py"):
        for mod in _imported_modules(py):
            if mod == "tools.base":
                continue
            assert not mod.startswith(("services", "tools")), f"{py} must not import {mod}"


def test_services_do_not_import_tools():
    for py in (SRC_ROOT / "services").rglob("*.py"):
        for mod in _imported_modules(py):
            assert not mod.startswith("tools"), f"{py} must not import {mod}"


def test_domain_models_do_not_import_schemas_or_fastapi():
    tools_root = SRC_ROOT / "tools"
    for py in tools_root.rglob("*.py"):
        if py.name != "models.py" and "models" not in py.relative_to(tools_root).parts:
            continue
        for mod in _imported_modules(py):
            assert "schemas" not in mod and not mod.startswith("fastapi"), (
                f"{py} must not import API/DTO module {mod}"
            )
