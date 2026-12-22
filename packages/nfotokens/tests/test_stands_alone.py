"""The package installs and runs with nothing of NfoForge around."""

import ast
from pathlib import Path
import subprocess
import sys

import nfotokens

SOURCE = Path(nfotokens.__file__).parent
ALLOWED = {
    "auto_qpf",
    "babelfish",
    "guessit",
    "iso639",
    "jinja2",
    "nfotokens",
    "pymediainfo",
    "rapidfuzz",
    "unidecode",
}
"""What pyproject.toml's dependencies are imported as, and the package itself."""


def test_it_imports_only_its_own_dependencies() -> None:
    foreign: dict[str, set[str]] = {}
    for file in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, f"{file} imports relatively"
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.partition(".")[0]
                if top not in ALLOWED and top not in sys.stdlib_module_names:
                    foreign.setdefault(top, set()).add(file.name)
    assert not foreign


def test_every_module_imports_without_nfoforge() -> None:
    modules = [
        ".".join(file.relative_to(SOURCE.parent).with_suffix("").parts)
        for file in SOURCE.rglob("*.py")
        if file.name not in ("__main__.py", "__init__.py")
    ]
    code = (
        "import importlib, sys\n"
        "sys.modules['nfoforge'] = None\n"
        f"for name in {modules!r}: importlib.import_module(name)\n"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_its_data_is_inside_it() -> None:
    assert (SOURCE / "data" / "audio_conventions.json").is_file()
    assert (SOURCE / "py.typed").is_file()
