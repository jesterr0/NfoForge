"""Logs shown to somebody: which can be read, and what is taken out."""

import json
from pathlib import Path

import pytest

from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.core.log_files import Redactor, log_files, read_log
from nfoforge.logger.nfo_forge_logger import LOG
from tests.repo_paths import build_app_paths


def test_only_logs_are_listed_and_read(tmp_path: Path) -> None:
    (tmp_path / "logs").mkdir()
    folder = tmp_path / "logs"
    for name in ("crash.log", "nfoforge_x.log", "nfoforge_x.log.1", "notes.txt"):
        (folder / name).write_text("line\n", encoding="utf-8")
    (tmp_path / "outside.log").write_text("no", encoding="utf-8")
    names = {log.name for log in log_files(folder)}
    assert names == {"crash.log", "nfoforge_x.log", "nfoforge_x.log.1"}
    for name in ("notes.txt", "../outside.log", "..\\outside.log", ""):
        with pytest.raises(LookupError):
            read_log(folder, name)
    assert log_files(tmp_path / "nothing") == []


def _old_logs(monkeypatch: pytest.MonkeyPatch, *profiles: str) -> Path:
    """Five old logs in this test's data folder, and `profiles` as its TOML."""
    paths = default_paths()
    paths.logs.mkdir(parents=True, exist_ok=True)
    paths.user_configs.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(LOG, "log_file", paths.logs / "nfoforge_now.log")
    for day in range(1, 6):
        (paths.logs / f"nfoforge_2026-07-0{day}_12-00-00_x.log").touch()
    for number, text in enumerate(profiles):
        (paths.user_configs / f"p{number}.toml").write_text(text, encoding="utf-8")
    return paths.logs


@pytest.mark.parametrize(
    ("profiles", "left"),
    [
        (["[general]\nlog_total = 2\n"], 2),
        (["[general]\nlog_total = 1\n", "[general]\nlog_total = 3\n"], 3),
        (["[general]\nlog_total = 1\n", "not toml"], 5),
        ([], 5),
    ],
)
def test_a_command_removes_old_logs_as_it_starts(
    monkeypatch: pytest.MonkeyPatch, profiles: list[str], left: int
) -> None:
    folder = _old_logs(monkeypatch, *profiles)
    main(["config", "path"])
    assert len(list(folder.glob("nfoforge_2026-*.log"))) == left


def test_serve_removes_old_logs_as_it_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    folder = _old_logs(monkeypatch, "[general]\nlog_total = 2\n")
    left: list[int] = []

    def serve(*_args: object) -> int:
        left.append(len(list(folder.glob("nfoforge_2026-*.log"))))
        return 0

    monkeypatch.setattr("nfoforge.cli.serve.cmd_serve", serve)
    main(["serve"])
    assert left == [2]


def test_logs_outside_the_data_folder_in_use_are_left(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _old_logs(monkeypatch, "[general]\nlog_total = 1\n")
    monkeypatch.setattr(LOG, "log_file", tmp_path / "elsewhere" / "nfoforge_now.log")
    main(["config", "path"])
    assert len(list(folder.iterdir())) == 5


def test_a_long_log_shows_whole_lines_of_its_end(tmp_path: Path) -> None:
    (tmp_path / "a.log").write_bytes(b"first line\nsecond line\nthird line\n")
    assert read_log(tmp_path, "a.log", 15) == "third line\n"
    assert read_log(tmp_path, "a.log", None).startswith("first")


def test_credentials_and_the_home_folder_are_taken_out(tmp_path: Path) -> None:
    paths = build_app_paths(tmp_path)
    paths.user_configs.mkdir(parents=True, exist_ok=True)
    paths.plugin_configs.mkdir(parents=True, exist_ok=True)
    (paths.user_configs / "one.toml").write_text(
        '[tracker.aither]\napi_key = "abc-123-def"\nupload_enabled = true\n'
        '[tracker.short]\npassword = "ab"\n',
        encoding="utf-8",
    )
    (paths.user_configs / "broken.toml").write_text("[", encoding="utf-8")
    (paths.plugin_configs / "p.json").write_text(
        json.dumps({"sites": [{"token": "plugin-secret"}]}), encoding="utf-8"
    )
    home = tmp_path / "home" / "me"
    redact = Redactor(paths, home)
    text = redact(
        f"sent abc-123-def and plugin-secret about {home / 'x.mkv'} {str(home)!r}"
    )
    assert "abc-123-def" not in text and "plugin-secret" not in text
    assert "me" not in text.replace("[redacted]", "")
    assert "about ~" in text  # "ab" is too short to look for
