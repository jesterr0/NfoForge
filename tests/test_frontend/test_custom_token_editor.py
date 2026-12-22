"""The user tokens table and what each token is for."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from nfoforge.backend.tokens import TokenSelection
from nfoforge.frontend.custom_widgets.custom_token_editor import CustomTokenEditor


def test_descriptions_are_shown_and_saved(qapp: QApplication) -> None:
    editor = CustomTokenEditor(token_types=list(TokenSelection))
    tokens = {
        "usr_a": ("one", TokenSelection.FILE_TOKEN),
        "usr_b": ("two", TokenSelection.NFO_TOKEN),
    }
    editor.load_tokens(tokens, {"usr_a": "The group"})
    first, second = editor.table.item(0, 2), editor.table.item(1, 2)
    assert first is not None and second is not None
    assert first.text() == "The group"
    second.setText("  Ends   every NFO ")
    assert editor.save_all() == tokens
    assert editor.descriptions == {"usr_a": "The group", "usr_b": "Ends every NFO"}
    first.setText("")
    editor.save_all()
    assert editor.descriptions == {"usr_b": "Ends every NFO"}
