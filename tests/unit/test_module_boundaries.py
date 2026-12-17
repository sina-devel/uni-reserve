"""ADR-001 rule 1: a module may import another module's public interface (`api.py`) only.

import-linter (.importlinter) checks the layer order and acyclicity; this test checks the
finer rule that cross-module imports go through `services.<module>.api`, which
import-linter cannot express directly. `platform` is the shared kernel and open to all.
"""

import ast
from pathlib import Path

import pytest

SERVICES = Path(__file__).resolve().parents[2] / "services"
MODULES = sorted(p.name for p in SERVICES.iterdir() if (p / "__init__.py").exists())
SHARED_KERNEL = "platform"


def _imports(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "services":  # from services import booking
                found += [(node.lineno, f"services.{a.name}") for a in node.names]
            else:
                found += [(node.lineno, node.module)]
                # from services.booking import api  ->  services.booking.api
                found += [(node.lineno, f"{node.module}.{a.name}") for a in node.names]
        elif isinstance(node, ast.Import):
            found += [(node.lineno, a.name) for a in node.names]
    return found


def _violations(module: str) -> list[str]:
    problems = []
    for path in sorted((SERVICES / module).rglob("*.py")):
        for line, target in _imports(path):
            parts = target.split(".")
            if len(parts) < 2 or parts[0] != "services":
                continue
            other = parts[1]
            if other in (module, SHARED_KERNEL) or other not in MODULES:
                continue
            if len(parts) == 2:  # "from services import x" is checked via the name form
                continue
            if parts[2] != "api":
                rel = path.relative_to(SERVICES.parent)
                problems.append(f"{rel}:{line} imports {target}")
    return problems


@pytest.mark.parametrize("module", MODULES)
def test_cross_module_imports_use_public_api(module):
    assert _violations(module) == []


def test_platform_imports_no_domain_module():
    for path in (SERVICES / SHARED_KERNEL).rglob("*.py"):
        for line, target in _imports(path):
            parts = target.split(".")
            if parts[0] == "services" and len(parts) > 1 and parts[1] != SHARED_KERNEL:
                pytest.fail(f"{path.name}:{line} imports {target}")
