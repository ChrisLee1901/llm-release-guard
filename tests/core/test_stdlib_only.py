import ast
import sys
from pathlib import Path

CORE = Path(__file__).parents[2] / "src" / "lrg" / "core"


def imported_roots(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module.split(".")[0]


def test_core_imports_only_stdlib():
    assert (CORE / "types.py").exists()
    bad = {
        (path.name, root)
        for path in CORE.rglob("*.py")
        for root in imported_roots(ast.parse(path.read_text(encoding="utf-8")))
        if root != "lrg" and root not in sys.stdlib_module_names
    }
    assert not bad
