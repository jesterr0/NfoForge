"""`nfoforge config edit`: the profile opens in the user's editor, and is
loaded again when the editor closes."""

from collections.abc import Callable, Iterator
import io
from pathlib import Path

import pytest

from nfoforge.cli.app import CliError
from nfoforge.cli.edit import EditOutcome, edit_profile, find_editor
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths

# --------------------------------------------------------------------------
# choosing the editor
# --------------------------------------------------------------------------


def test_visual_wins_over_editor_and_keeps_its_arguments() -> None:
    environ = {"VISUAL": "code --wait", "EDITOR": "nano"}

    assert find_editor(environ, windows=False) == ["code", "--wait"]


def test_editor_is_used_without_visual() -> None:
    assert find_editor({"EDITOR": "vim"}, windows=False) == ["vim"]


def test_windows_falls_back_to_notepad() -> None:
    assert find_editor({}, windows=True) == ["notepad"]


def test_a_windows_editor_path_with_spaces_and_quotes() -> None:
    environ = {"EDITOR": '"C:\\Program Files\\Notepad++\\notepad++.exe" -multiInst'}

    assert find_editor(environ, windows=True) == [
        "C:\\Program Files\\Notepad++\\notepad++.exe",
        "-multiInst",
    ]


def test_elsewhere_the_first_installed_fallback_is_used() -> None:
    installed = {"vim"}

    editor = find_editor(
        {}, windows=False, which=lambda name: name if name in installed else None
    )

    assert editor == ["vim"]


def test_no_editor_at_all_says_to_set_one() -> None:
    with pytest.raises(CliError, match="Set EDITOR"):
        find_editor({}, windows=False, which=lambda _name: None)


# --------------------------------------------------------------------------
# editing
# --------------------------------------------------------------------------
class Session:
    """A scripted editor and user, for `edit_profile`."""

    def __init__(self, path: Path, edits: list[str], replies: list[str]) -> None:
        self.path = path
        self.edits: Iterator[str] = iter(edits)
        self.replies: Iterator[str] = iter(replies)
        self.backups: list[bytes] = []
        self.out = io.StringIO()

    def open_editor(self, target: Path) -> None:
        target.write_text(next(self.edits), encoding="utf-8")

    def backup(self, original: bytes) -> Path:
        self.backups.append(original)
        return self.path.with_suffix(".bak")

    def run(self, load_problem: Callable[[], str | None]) -> EditOutcome:
        return edit_profile(
            self.path,
            open_editor=self.open_editor,
            load_problem=load_problem,
            backup=self.backup,
            ask=lambda _prompt: next(self.replies),
            out=self.out,
        )


def _loads_when_valid(path: Path) -> Callable[[], str | None]:
    return lambda: None if "valid" in path.read_text(encoding="utf-8") else "broken"


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    path = tmp_path / "main.toml"
    path.write_text("original", encoding="utf-8")
    return path


def test_closing_without_a_change_takes_no_backup(profile: Path) -> None:
    session = Session(profile, edits=["original"], replies=[])

    outcome = session.run(lambda: None)

    assert not outcome.changed and outcome.loads
    assert session.backups == []
    assert session.out.getvalue() == "No changes.\n"


def test_a_change_that_loads_is_kept_with_a_backup(profile: Path) -> None:
    session = Session(profile, edits=["valid edit"], replies=[])

    outcome = session.run(_loads_when_valid(profile))

    assert outcome.changed and outcome.loads
    assert profile.read_text(encoding="utf-8") == "valid edit"
    assert session.backups == [b"original"]


def test_a_broken_change_can_be_edited_again(profile: Path) -> None:
    session = Session(profile, edits=["oops", "valid now"], replies=["e"])

    outcome = session.run(_loads_when_valid(profile))

    assert outcome.loads
    assert profile.read_text(encoding="utf-8") == "valid now"
    assert "no longer loads: broken" in session.out.getvalue()


def test_a_broken_change_can_be_undone(profile: Path) -> None:
    session = Session(profile, edits=["oops"], replies=["what?", "R"])

    outcome = session.run(_loads_when_valid(profile))

    assert not outcome.changed and outcome.loads
    assert profile.read_text(encoding="utf-8") == "original"


def test_a_broken_change_can_be_kept_knowingly(profile: Path) -> None:
    session = Session(profile, edits=["oops"], replies=["keep"])

    outcome = session.run(_loads_when_valid(profile))

    assert outcome.changed and not outcome.loads
    assert profile.read_text(encoding="utf-8") == "oops"
    assert "the original is at" in session.out.getvalue()


# --------------------------------------------------------------------------
# the command
# --------------------------------------------------------------------------
@pytest.fixture
def data_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )
    beside = tmp_path / "beside_the_executable"
    beside.mkdir()
    monkeypatch.setattr("nfoforge.config.layout_apply.CURRENT_DIR", beside)
    main(["--no-input", "setup", "--no-import"], io.StringIO(), io.StringIO())
    monkeypatch.setattr(
        "nfoforge.cli.main.is_interactive", lambda no_input: not no_input
    )
    monkeypatch.setenv("EDITOR", "fake-editor")
    return default_paths().user_configs


def _editor(
    monkeypatch: pytest.MonkeyPatch, change: Callable[[str], str]
) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake(command: list[str], path: Path) -> None:
        calls.append(command)
        path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")

    monkeypatch.setattr("nfoforge.cli.main.run_editor", fake)
    return calls


def _run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), out, err)
    return code, out.getvalue(), err.getvalue()


def test_edit_opens_the_profile_and_checks_it_afterwards(
    monkeypatch: pytest.MonkeyPatch, data_folder: Path
) -> None:
    calls = _editor(
        monkeypatch,
        lambda text: text.replace('crop_mode = "AUTO"', 'crop_mode = "manual"'),
    )

    code, out, _err = _run("config", "edit")

    assert code == ExitCode.OK
    assert calls == [["fake-editor"]]
    profile = data_folder / "config.toml"
    assert 'crop_mode = "manual"' in profile.read_text(encoding="utf-8")
    assert f"Opening {profile} in fake-editor" in out
    assert "Saved. The original is at" in out
    assert "No problems found" in out  # the check ran
    assert len(list((data_folder / "old_configs").glob("config_*.toml"))) == 1


def test_a_typo_is_caught_and_can_be_undone(
    monkeypatch: pytest.MonkeyPatch, data_folder: Path
) -> None:
    profile = data_folder / "config.toml"
    before = profile.read_text(encoding="utf-8")
    _editor(
        monkeypatch,
        lambda text: text.replace('crop_mode = "AUTO"', 'crop_mode = "AUTOO"'),
    )
    monkeypatch.setattr("sys.stdin", io.StringIO("r\n"))

    code, out, _err = _run("config", "edit")

    assert code == ExitCode.OK
    assert "'AUTOO' is not one of DISABLED, AUTO, MANUAL" in out
    assert profile.read_text(encoding="utf-8") == before


def test_edit_needs_a_terminal(data_folder: Path) -> None:
    code, _out, err = _run("--no-input", "config", "edit")

    assert code == ExitCode.FAILED
    assert "needs a terminal" in err


def test_closed_input_at_the_question_restores_the_original(profile: Path) -> None:
    session = Session(profile, edits=["oops"], replies=["\n", ""])

    outcome = session.run(_loads_when_valid(profile))

    assert not outcome.changed
    assert profile.read_text(encoding="utf-8") == "original"


def test_no_change_to_a_broken_profile_says_it_still_does_not_load(
    profile: Path,
) -> None:
    session = Session(profile, edits=["original"], replies=[])

    outcome = session.run(lambda: "broken")

    assert not outcome.loads
    assert "No changes, and the profile does not load: broken" in session.out.getvalue()
