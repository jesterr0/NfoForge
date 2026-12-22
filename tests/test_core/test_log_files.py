"""Logs shown to somebody: which can be read, and what is taken out."""

import json
from pathlib import Path

import pytest

from nfoforge.core.log_files import Redactor, log_files, read_log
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
