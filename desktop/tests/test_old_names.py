"""Plugins built before the desktop app had its own folder still find it."""

from importlib import import_module

import pytest

from nfoforge._moved import MOVED_TO_DESKTOP


@pytest.mark.parametrize(
    ("old", "new"),
    [
        *MOVED_TO_DESKTOP.items(),
        ("nfoforge.frontend", "nfoforge_desktop"),
        ("nfoforge.frontend.global_signals", "nfoforge_desktop.global_signals"),
        (
            "nfoforge.frontend.custom_widgets.combo_box",
            "nfoforge_desktop.custom_widgets.combo_box",
        ),
    ],
)
def test_the_old_name_is_the_same_module(old: str, new: str) -> None:
    assert import_module(old) is import_module(new)
