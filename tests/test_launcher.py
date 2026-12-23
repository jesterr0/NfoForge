"""The launcher settles the data folder before anything else is imported."""

from pathlib import Path

import pytest

from nfoforge import launcher
import nfoforge.cli.main
from nfoforge.config.paths import default_paths


@pytest.fixture(autouse=True)
def plain_argv(monkeypatch: pytest.MonkeyPatch) -> None:
    """No `--data-dir` unless a test gives one, and none left behind after."""
    monkeypatch.setattr(launcher.sys, "argv", ["nfoforge"])
    monkeypatch.setattr("nfoforge.config.paths._chosen_data_dir", None)


def test_the_command_line_entry_runs_the_command_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(nfoforge.cli.main, "main", lambda: 3)

    with pytest.raises(SystemExit) as exited:
        launcher.cli()

    assert exited.value.code == 3


def test_the_command_line_entry_chooses_the_data_dir_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The logger opens its file in the data folder as it is imported, so the
    folder has to be settled before the interface is."""
    seen: list[Path] = []

    def record() -> int:
        seen.append(default_paths().state_root)
        return 0

    monkeypatch.setattr(launcher.sys, "argv", ["nfoforge", "--data-dir", str(tmp_path)])
    monkeypatch.setattr(nfoforge.cli.main, "main", record)

    with pytest.raises(SystemExit):
        launcher.cli()

    assert seen == [tmp_path.resolve()]
