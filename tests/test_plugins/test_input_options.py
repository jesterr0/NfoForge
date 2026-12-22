"""The options an input plugin declares for a form to offer."""

from typing import Any

import pytest

from nfoforge.exceptions import PluginError
from nfoforge.plugins.api import PluginDefinition, PluginOption, PluginOptionKind
from nfoforge.plugins.manager import PluginManager


def _register(options: Any, **definition: Any) -> None:
    definition.setdefault("input_preparer", lambda _request: None)
    PluginManager().register(
        "example",
        PluginDefinition(
            display_name="Example", version="1", input_options=options, **definition
        ),
        "test",
    )


def test_options_register() -> None:
    _register(
        (
            PluginOption("folder", "Folder", PluginOptionKind.FOLDER),
            PluginOption("note", "Note"),
        )
    )


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ("text", "must be a sequence"),
        (["folder"], "must be PluginOption"),
        ([PluginOption("a", "A", "folder")], "must be PluginOption"),  # type: ignore[arg-type]
        ([PluginOption("a=b", "A")], "spaces or '='"),
        ([PluginOption("", "A")], "spaces or '='"),
        ([PluginOption("a", " ")], "needs a label"),
        ([PluginOption("a", "A"), PluginOption("a", "B")], "twice"),
    ],
)
def test_bad_options_are_refused(options: Any, reason: str) -> None:
    with pytest.raises(PluginError, match=reason):
        _register(options)


def test_options_need_a_preparer_to_read_them() -> None:
    with pytest.raises(PluginError, match="needs an input_preparer"):
        _register(
            [PluginOption("a", "A")],
            input_preparer=None,
            token_replacer=lambda _r: None,
        )
