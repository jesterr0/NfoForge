"""Give NfoForge a new version, everywhere it is written.

    poe bump 3.0.0    set it
    poe bump          bring the rest up to pyproject.toml, after `uv version 3.0.0`

pyproject.toml and uv.lock (by uv), nfoforge/version.py and the changelog's [Unreleased] heading. Nothing is committed.
The package nfotokens has a version of its own.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re
import subprocess
import sys
import tomllib

from semver import VersionInfo

ROOT = Path(__file__).resolve().parents[1]


def project_version() -> str:
    text = (ROOT / "pyproject.toml").read_text("utf-8")
    return tomllib.loads(text)["project"]["version"]


def replace(name: str, pattern: str, new: str) -> bool:
    """Whether `pattern` was found; the file is only written when it changes."""
    path = ROOT / name
    # its line endings stay as they are
    with path.open(encoding="utf-8", newline="") as file:
        before = file.read()
    after, found = re.subn(pattern, new, before, count=1, flags=re.MULTILINE)
    if after != before:
        with path.open("w", encoding="utf-8", newline="") as file:
            file.write(after)
        print("changed", name)
    return bool(found)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("version", nargs="?", help="as in 3.0.0; left out, pyproject's")
    version = parser.parse_args().version or project_version()
    if not VersionInfo.is_valid(version):
        parser.error(f"{version} is not a version like 3.0.0")

    if version != project_version():
        # --no-sync: a plain sync would take the extras out of the environment
        subprocess.run(  # noqa: S603
            ["uv", "version", version, "--no-sync"],  # noqa: S607
            cwd=ROOT,
            check=True,
        )
    if not replace(
        "nfoforge/version.py",
        r'^__version__ = VersionInfo\.parse\(".*"\)',
        f'__version__ = VersionInfo.parse("{version}")',
    ):
        sys.exit("nfoforge/version.py has no __version__ line to change")
    if not replace(
        "CHANGELOG.md", r"^## \[Unreleased\]", f"## [{version}] - {date.today()}"
    ) and not replace("CHANGELOG.md", rf"^(## \[{re.escape(version)}\])", r"\1"):
        print(f"CHANGELOG.md has nothing about {version}")
    print(f"NfoForge is {version}")


if __name__ == "__main__":
    main()
