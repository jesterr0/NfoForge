from pathlib import Path
import tomllib

from nfoforge.version import __version__


def test_the_version_is_the_same_everywhere() -> None:
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]
    lock = tomllib.loads((root / "uv.lock").read_text("utf-8"))["package"]
    locked = next(p["version"] for p in lock if p["name"] == "nfoforge")

    said = "run `poe bump` after `uv version`"
    assert (project["version"], locked) == (str(__version__),) * 2, said
