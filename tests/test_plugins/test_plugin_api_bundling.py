"""Every plugin-facing module must be one the frozen build collects.

PyInstaller assembles its module list by walking imports from the entry script,
so a module in `nfoforge/plugins` that no NfoForge code imports does not enter
the bundle. It works when NfoForge runs from source, and a plugin that imports it
then fails with `No module named ...` in a release alone.
"""

import ast
from pathlib import Path

from tests.repo_paths import REPO_ROOT

HOST_SOURCE = REPO_ROOT / "nfoforge"
PLUGIN_PACKAGE = HOST_SOURCE / "plugins"


def dotted_name(module: Path) -> str:
    """The importable name of a source file, e.g. `nfoforge.plugins.api`."""
    return ".".join(module.relative_to(REPO_ROOT).with_suffix("").parts)


def imported_names(module: Path) -> set[str]:
    """Every dotted name a source file imports.

    `from x.y import z` contributes both `x.y` and `x.y.z`, because that syntax
    cannot be told apart from an attribute import without resolving it. The
    extra name is harmless: these are only ever looked up, never trusted to be
    modules.
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        # a relative import addresses the importing package, not this one
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_every_plugin_module_is_imported_by_nfoforge() -> None:
    imported_by_host: set[str] = set()
    for source in HOST_SOURCE.rglob("*.py"):
        imported_by_host |= imported_names(source)

    unreached = sorted(
        name
        for module in PLUGIN_PACKAGE.glob("*.py")
        if (name := dotted_name(module)) not in imported_by_host
    )

    assert not unreached, (
        "these modules in nfoforge/plugins are imported by no NfoForge code, so "
        "PyInstaller will not collect them and any plugin importing one will "
        f"fail to load in a release build: {unreached}"
    )
