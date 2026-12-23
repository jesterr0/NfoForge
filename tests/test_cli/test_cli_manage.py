"""`config get/set/backup/restore`, `jobs delete`, `clear` and `completion`."""

import io
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from typing import Any
import zipfile

import pytest

from nfoforge.cli import completion, manage
from nfoforge.cli.app import CliError
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.cli.main import build_parser
from nfoforge.config.paths import default_paths
from nfoforge.enums.automation import JobState
from nfoforge.server.instance import Instance
from tests.test_cli.test_cli_config import _run, quiet_environment

__all__ = ["quiet_environment"]  # fixture


@pytest.fixture(autouse=True)
def profile(quiet_environment: None) -> Path:
    assert _run("setup", "--no-import")[0] == 0
    return default_paths().user_configs / "config.toml"


def test_a_setting_is_shown_and_changed(profile: Path) -> None:
    assert _run("config", "set", "general.timeout", "91")[0] == 0
    assert _run("config", "get", "general.timeout")[1] == "91\n"
    assert "general.timeout = 91\n" in _run("config", "get", "general")[1]
    assert list((profile.parent / "old_configs").iterdir())
    assert "already" in _run("config", "set", "general.timeout", "91")[1]

    code, _out, err = _run("config", "set", "general.timeout", "soon")
    assert (code, "is a number" in err) == (ExitCode.FAILED, True)
    code, _out, err = _run("config", "get", "general.time_out")
    assert (code, "no setting" in err) == (ExitCode.FAILED, True)


def test_a_credential_comes_from_standard_input_and_is_never_shown(
    profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("very-secret\n"))
    code, out, err = _run("config", "set", "tracker.aither.api_key")
    assert code == 0, err
    assert "very-secret" in profile.read_text(encoding="utf-8")
    out += _run("config", "get", "tracker.aither")[1]
    assert "tracker.aither.api_key = (set)" in out
    assert "very-secret" not in out


def test_every_setting_can_be_written_back_as_it_is_shown(profile: Path) -> None:
    from nfoforge.core.profile_settings import read_form, save_changes

    form = read_form("config", profile)
    same = {
        path: manage.typed(found, manage.shown(found))
        for path, found in form.fields().items()
        if found.kind != "secret"
    }
    assert save_changes("config", profile, form.version, same).changed == []


def test_a_profile_is_made_copied_and_deleted(profile: Path, tmp_path: Path) -> None:
    assert _run("config", "set", "general.timeout", "91")[0] == 0
    folder = str(tmp_path)
    assert _run("config", "set", "general.release_folder", folder)[0] == 0
    assert _run("config", "new", "fresh")[0] == 0
    assert _run("config", "new", "second", "--from", "config")[0] == 0

    def setting(name: str, path: str) -> str:
        return _run("--config", name, "config", "get", path)[1].strip()

    assert setting("fresh", "general.timeout") != "91"
    assert setting("second", "general.timeout") == "91"
    # one folder is not watched by two profiles
    assert setting("second", "general.release_folder") == ""
    assert setting("config", "general.release_folder") == folder

    for taken in ("second", "a/b", " ", "con"):
        assert _run("config", "new", taken)[0] == ExitCode.FAILED
    assert _run("config", "new", "other", "--from", "nope")[0] == ExitCode.FAILED

    server = Instance(default_paths().state_root)
    assert server.acquire()
    try:
        code, _out, err = _run("config", "delete", "second")
        assert (code, "web UI is running" in err) == (ExitCode.FAILED, True)
    finally:
        server.release()
    code, out, _err = _run("config", "delete", "second")
    assert (code, "old_configs" in out) == (0, True)
    assert _run("config", "delete", "fresh")[0] == 0
    code, _out, err = _run("config", "delete", "config")
    assert (code, "only profile" in err) == (ExitCode.FAILED, True)
    assert [path.name for path in profile.parent.glob("*.toml")] == ["config.toml"]


def test_a_backup_goes_and_comes_back(profile: Path, tmp_path: Path) -> None:
    paths = default_paths()
    paths.templates.mkdir(parents=True, exist_ok=True)
    (paths.templates / "spare.txt").write_text("{{ title }}", encoding="utf-8")
    paths.plugin_configs.mkdir(parents=True, exist_ok=True)
    plugin = paths.plugin_configs / "p.json"
    plugin.write_text('{"key": "plugin-secret"}', encoding="utf-8")
    text = profile.read_text(encoding="utf-8")
    assert 'api_key = ""' in text
    profile.write_text(
        text.replace('api_key = ""', 'api_key = "very-secret"', 1), encoding="utf-8"
    )

    def inside(archive: Path) -> dict[str, str]:
        with zipfile.ZipFile(archive) as file:
            return {name: file.read(name).decode() for name in file.namelist()}

    plain, full = tmp_path / "plain.zip", tmp_path / "full.zip"
    assert _run("config", "backup", str(plain))[0] == 0
    assert "secret" not in "".join(inside(plain).values())
    assert _run("config", "backup", str(plain))[0] == ExitCode.FAILED  # there already
    assert _run("config", "backup", str(full), "--with-credentials")[0] == 0
    assert "very-secret" in inside(full)["profiles/config.toml"]
    assert "plugins/p.json" in inside(full)

    profile.unlink()
    (paths.templates / "spare.txt").unlink()
    plugin.write_text("{}", encoding="utf-8")
    code, out, err = _run("config", "restore", str(full))
    assert code == 0, err
    assert "very-secret" in profile.read_text(encoding="utf-8")
    assert (paths.templates / "spare.txt").is_file()
    assert plugin.read_text(encoding="utf-8") == "{}"  # yours is kept
    assert "p.json -- skipped" in out
    assert _run("config", "restore", str(full), "--conflict", "replace")[0] == 0
    assert "plugin-secret" in plugin.read_text(encoding="utf-8")


def _jobs(tmp_path: Path, state: JobState) -> list[Any]:
    folder = tmp_path / "jobs" / "abc"
    folder.mkdir(parents=True)
    return [SimpleNamespace(path=folder, state=state, name="A movie")]


def test_a_job_is_deleted_once_it_is_agreed_to(tmp_path: Path) -> None:
    jobs, out = _jobs(tmp_path, JobState.COMPLETE), io.StringIO()
    with pytest.raises(CliError, match="--yes"):
        manage.delete_jobs(jobs, out, yes=False, ask=None)
    manage.delete_jobs(jobs, out, yes=False, ask=lambda _prompt: "\n")
    assert jobs[0].path.exists()
    manage.delete_jobs(jobs * 2, out, yes=False, ask=lambda _prompt: "y\n")
    assert not jobs[0].path.exists()


def test_a_draft_is_left_to_a_running_web_ui(tmp_path: Path) -> None:
    jobs = _jobs(tmp_path, JobState.DRAFT)
    server = Instance(default_paths().state_root)
    assert server.acquire()
    try:
        with pytest.raises(CliError, match="web UI is running"):
            manage.delete_jobs(jobs, io.StringIO(), yes=True, ask=None)
    finally:
        server.release()
    assert manage.delete_jobs(jobs, io.StringIO(), yes=True, ask=None) == 0


def test_clear_shows_before_it_deletes() -> None:
    code, out, err = _run("clear")
    assert (code, err) == (0, "")
    assert "Nothing deleted" in out
    assert _run("clear", "--apply")[1].endswith("Deleted 0, 0 B.\n")
    assert _run("clear", "--older-than", "0")[0] == ExitCode.FAILED


@pytest.mark.parametrize("shell", completion.SHELLS)
def test_completion_knows_the_commands(shell: str) -> None:
    code, out, _err = _run("completion", shell)
    assert code == 0
    for word in ("jobs", "delete", "config", "restore", "with-credentials"):
        assert word in out


def test_powershell_completes() -> None:
    if sys.platform != "win32":
        pytest.skip("Windows PowerShell")
    script = completion.script(build_parser(), "powershell")
    line = "nfoforge jobs de"
    ask = f"(TabExpansion2 '{line}' {len(line)}).CompletionMatches.CompletionText"
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"],  # noqa: S607
        input=f"{script}\n\n{ask}\n",
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert done.stdout.split() == ["delete"], done.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses")
def test_a_profile_being_read_is_deleted_a_moment_later(
    profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows moves no file that is open, and the web UI reads them often."""
    assert _run("config", "new", "second")[0] == 0
    rename, tries = Path.rename, []

    def busy_at_first(self: Path, target: Path) -> Path:
        tries.append(self)
        if len(tries) < 3:
            raise PermissionError("in use")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", busy_at_first)
    assert _run("config", "delete", "second")[0] == 0
    assert len(tries) == 3
    assert not profile.with_name("second.toml").exists()
