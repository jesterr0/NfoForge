"""What the desktop app draws with is there: Qt shows nothing for a missing file."""

from pathlib import Path
import re

import pytest

from nfoforge_desktop.assets import desktop_assets

SOURCE = Path(__file__).parents[1] / "nfoforge_desktop"
NAMED = sorted(
    {
        name
        for file in SOURCE.rglob("*.py")
        for name in re.findall(
            r"""["']([\w-]+\.(?:png|ico|svg|ttf))["']""", file.read_text("utf-8")
        )
    }
    - {"hammer_merged.png", "_dark.svg", "filename.png"}
    # NfoForge's own icon is with the rest of its assets; the others are no names
)


@pytest.mark.parametrize("name", NAMED)
def test_a_picture_the_code_names_exists(name: str) -> None:
    assert list(desktop_assets().rglob(name))


def test_its_font_is_there() -> None:
    assert list((desktop_assets() / "fonts").rglob("Roboto-Regular.ttf"))
