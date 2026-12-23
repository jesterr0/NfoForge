from pathlib import Path

import pytest

from nfoforge.backend.template_selector import (
    TemplateSelectorBackEnd,
)
from nfoforge.config.paths import DATA_DIR_ENV_VAR


def test_read_template_returns_none_when_file_missing_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # a template can be deleted from disk (or by another open template editor
    # pointed at the same directory) after being listed but before being read;
    # this used to let FileNotFoundError escape instead of degrading to None
    backend = TemplateSelectorBackEnd(tmp_path / "templates")
    template_path = tmp_path / "templates" / "ghost.txt"
    template_path.write_text("body", encoding="utf-8")
    backend.load_templates()
    template_path.unlink()

    assert backend.read_template(name="ghost") is None
    assert "ghost" not in backend.templates


def test_read_template_by_idx_returns_none_when_file_missing_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = TemplateSelectorBackEnd(tmp_path / "templates")
    template_path = tmp_path / "templates" / "ghost.txt"
    template_path.write_text("body", encoding="utf-8")
    backend.load_templates()
    template_path.unlink()

    assert backend.read_template(idx=0) is None
    assert backend.templates == {}


def test_read_template_by_idx_out_of_range_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # a stale index from a combo box that outgrew this cache (e.g. another
    # editor deleted entries) must degrade to None rather than IndexError
    backend = TemplateSelectorBackEnd(tmp_path / "templates")

    assert backend.read_template(idx=3) is None


def test_load_templates_tolerates_a_missing_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the whole templates directory could be removed out from under the app
    # while it is running; listing it again must not raise
    backend = TemplateSelectorBackEnd(tmp_path / "templates")
    backend.template_dir.rmdir()

    assert backend.load_templates() == {}


def test_templates_come_from_the_data_directory_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Templates are the user's work, so they live with the user's own files.

    Read from the installation instead and two things go wrong at once: the
    templates the migration just moved are invisible, and the directory being
    read is inside a release folder the user is told they may replace wholesale.
    """
    monkeypatch.setenv(DATA_DIR_ENV_VAR, str(tmp_path / "data"))

    backend = TemplateSelectorBackEnd()

    assert backend.template_dir == tmp_path / "data" / "templates"


def test_a_template_directory_can_be_given_explicitly(tmp_path: Path) -> None:
    """So a caller -- or a test -- can work somewhere other than the default."""
    chosen = tmp_path / "somewhere else"

    assert TemplateSelectorBackEnd(chosen).template_dir == chosen
