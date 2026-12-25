"""The `nfoforge` command line."""

import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.cli import app as cli_app, main as cli_main
from nfoforge.cli.app import CliError, choose_profile
from nfoforge.cli.console import ConsoleSink, TerminalPrompter, is_interactive
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.cli.main import build_parser, main, parse_answer, report
from nfoforge.config.presets import RunPreset
from nfoforge.core.workflow.answers import Field, FieldKind
from nfoforge.core.workflow.decisions import (
    DECLINED,
    Decision,
    DecisionKind,
    DecisionShape,
    plugin_subject,
)
from nfoforge.core.workflow.engine import WorkflowResult
from nfoforge.core.workflow.events import LogLevel, LogLine, ProgressEvent, StageStarted
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.core.workflow.stages import Stage
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.logging_settings import LogLevel as LogFileLevel
from nfoforge.enums.tracker_selection import TrackerSelection


# --------------------------------------------------------------------------
# small pieces
# --------------------------------------------------------------------------
def test_output_its_encoding_lacks_does_not_stop_a_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """As when Windows sends the output to a file or a pipe."""
    written = io.BytesIO()
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(written, encoding="cp1252"))
    monkeypatch.setattr(cli_main.completion, "script", lambda *_: "\u2714 Amélie\n")
    assert main(["completion", "bash"]) == ExitCode.OK
    cli_main.sys.stdout.flush()
    assert written.getvalue().split() == [b"?", "Amélie".encode("cp1252")]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("yes", True),
        ("N", False),
        ("2", 2),
        (
            '{"a.mkv": {"season": 1, "episode": 2}}',
            {"a.mkv": {"season": 1, "episode": 2}},
        ),
        ("tt0133093", "tt0133093"),
    ],
)
def test_parse_answer(text: str, value: Any) -> None:
    assert parse_answer(text) == value


def test_upload_arguments() -> None:
    args = build_parser().parse_args(
        [
            "-c",
            "main",
            "upload",
            "x.mkv",
            "--trackers",
            "AITHER,HUNO",
            "--no-rename",
            "--token",
            "prompt_notes=hi",
        ]
    )

    assert args.config == "main"
    assert args.trackers == "AITHER,HUNO"
    assert args.rename is False
    assert args.no_screenshots is None
    assert args.token == ["prompt_notes=hi"]


def _with_environment(*argv: str) -> Any:
    args = build_parser().parse_args([*argv, "trackers"])
    cli_main._apply_environment(args)
    return args


def test_global_options_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli_main.CONFIG_ENV_VAR, "main")
    monkeypatch.setenv(cli_main.REVIEW_PORT_ENV_VAR, "9000")
    monkeypatch.setenv("NFOFORGE_PLAIN", "true")
    monkeypatch.setenv("NFOFORGE_NO_INPUT", "0")
    monkeypatch.setenv("NFOFORGE_QUIET", "")

    args = _with_environment()
    assert (args.config, args.review_port) == ("main", 9000)
    assert (args.plain, args.no_input, args.quiet) == (True, False, False)

    args = _with_environment("-c", "other", "--review-port", "9001", "--no-input")
    assert (args.config, args.review_port) == ("other", 9001)
    assert args.no_input is True


@pytest.mark.parametrize("name", ["NFOFORGE_REVIEW_PORT", "NFOFORGE_PLAIN"])
def test_an_unreadable_variable_is_named(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv(name, "maybe")
    err = io.StringIO()
    assert main(["trackers"], io.StringIO(), err) == ExitCode.FAILED
    assert name in err.getvalue()


def test_several_profiles_need_a_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_app, "available_profiles", lambda: ["a", "b"])

    assert choose_profile("a.toml") == "a"
    with pytest.raises(CliError, match="--config: a, b"):
        choose_profile(None)
    with pytest.raises(CliError, match="No profile named"):
        choose_profile("c")

    monkeypatch.setattr(cli_app, "available_profiles", lambda: ["only"])
    assert choose_profile(None) == "only"


def test_no_input_means_nobody_to_ask() -> None:
    assert not is_interactive(no_input=True)
    assert not is_interactive(io.StringIO(), io.StringIO())


# --------------------------------------------------------------------------
# console
# --------------------------------------------------------------------------
def test_the_console_sink_splits_streams_and_skips_piped_progress() -> None:
    out, err = io.StringIO(), io.StringIO()
    sink = ConsoleSink(out, err)

    sink.emit(StageStarted("series_match"))
    sink.emit(ProgressEvent("screenshots", "Generating", 1, 6))
    sink.emit(LogLine("found it"))
    sink.emit(LogLine("careful", LogLevel.WARNING))
    sink.emit(LogLine("broke", LogLevel.ERROR))
    sink.emit(LogLine("noise", LogLevel.DEBUG))

    assert out.getvalue() == "== series match ==\nfound it\n"
    assert err.getvalue() == "warning: careful\nerror: broke\n"
    assert sink.shown_errors == {"broke"}


def _ask(decision: Decision, typed: str) -> Any:
    return TerminalPrompter(io.StringIO(typed), io.StringIO())(decision)


def test_the_prompter_asks_each_kind_its_own_way() -> None:
    choice = Decision(
        DecisionKind.SEARCH_RESULT, "Which?", options=("603", "604"), default="603"
    )
    assert _ask(choice, "2\n") == "604"
    assert _ask(choice, "\n") == "603"
    assert _ask(choice, "9\nq\n") is DECLINED

    dupes = Decision(DecisionKind.DUPES_FOUND, "Upload anyway?", subject="AITHER")
    assert _ask(dupes, "y\n") is True
    assert _ask(dupes, "\n") is False
    assert _ask(dupes, "") is DECLINED

    tokens = Decision(
        DecisionKind.PROMPT_TOKENS, "Tokens", context={"tokens": ["a", "b"]}
    )
    assert _ask(tokens, "one\ntwo\n") == {"a": "one", "b": "two"}

    episodes = Decision(
        DecisionKind.EPISODE_MAPPING, "Map", context={"files": ["x.mkv", "y.mkv"]}
    )
    assert _ask(episodes, "S01E02\nbad\n1 3\n") == {
        "x.mkv": {"season": 1, "episode": 2},
        "y.mkv": {"season": 1, "episode": 3},
    }

    assert _ask(Decision(DecisionKind.MAL_ID, "MAL?"), "\n") is None


# --------------------------------------------------------------------------
# exit codes
# --------------------------------------------------------------------------
PICK = Decision(DecisionKind.SEARCH_RESULT, "Which?", options=("1", "2"))


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (WorkflowResult(JobState.COMPLETE, Stage.PROCESS), ExitCode.OK),
        (
            WorkflowResult(
                JobState.COMPLETE,
                Stage.PROCESS,
                outcomes={TrackerSelection.AITHER: TrackerRunOutcome.UPLOAD_FAILED},
            ),
            ExitCode.PARTIAL,
        ),
        (
            WorkflowResult(
                JobState.COMPLETE,
                Stage.PROCESS,
                outcomes={
                    TrackerSelection.AITHER: TrackerRunOutcome.UPLOADED,
                    TrackerSelection.HUNO: TrackerRunOutcome.NOT_ATTEMPTED,
                },
            ),
            ExitCode.PARTIAL,
        ),
        (
            WorkflowResult(
                JobState.COMPLETE,
                Stage.PROCESS,
                outcomes={TrackerSelection.AITHER: TrackerRunOutcome.SKIPPED},
            ),
            ExitCode.OK,
        ),
        (
            WorkflowResult(
                JobState.WAITING_FOR_INPUT, Stage.SEARCH, Path("j/abc"), decision=PICK
            ),
            ExitCode.WAITING,
        ),
        (
            WorkflowResult(
                JobState.FAILED, Stage.SEARCH, error="nobody", decision=PICK
            ),
            ExitCode.REFUSED,
        ),
        (WorkflowResult(JobState.FAILED, Stage.INPUT, error="gone"), ExitCode.FAILED),
    ],
)
def test_report_exit_codes(result: WorkflowResult, code: ExitCode) -> None:
    assert report(result, io.StringIO(), io.StringIO()) is code


def test_a_waiting_run_says_how_to_answer_it() -> None:
    err = io.StringIO()

    report(
        WorkflowResult(
            JobState.WAITING_FOR_INPUT, Stage.SEARCH, Path("jobs/abc"), decision=PICK
        ),
        io.StringIO(),
        err,
    )

    assert "nfoforge jobs answer abc VALUE" in err.getvalue()


def test_a_refused_run_says_how_to_answer_it() -> None:
    err = io.StringIO()

    report(
        WorkflowResult(
            JobState.FAILED, Stage.SEARCH, Path("jobs/abc"), "nobody", decision=PICK
        ),
        io.StringIO(),
        err,
    )

    assert "nfoforge jobs answer abc VALUE" in err.getvalue()


def test_a_partial_run_names_its_archive() -> None:
    out = io.StringIO()

    code = report(
        WorkflowResult(
            JobState.COMPLETE,
            Stage.PROCESS,
            Path("jobs/abc"),
            outcomes={TrackerSelection.AITHER: TrackerRunOutcome.UPLOAD_FAILED},
        ),
        out,
        io.StringIO(),
    )

    assert code is ExitCode.PARTIAL
    assert "Archived as job abc." in out.getvalue()


# --------------------------------------------------------------------------
# commands, with the workflow stubbed
# --------------------------------------------------------------------------
class _Workflow:
    started: list[tuple[ReleaseRequest, dict]] = []
    resumed: list[tuple[Path, dict]] = []

    def __init__(self, _config: object, **_kwargs: object) -> None:
        pass

    def start(self, request: ReleaseRequest, answers: dict) -> WorkflowResult:
        _Workflow.started.append((request, answers))
        return WorkflowResult(JobState.COMPLETE, Stage.PROCESS)

    def resume(self, path: Path, answers: dict) -> WorkflowResult:
        _Workflow.resumed.append((path, answers))
        return WorkflowResult(JobState.COMPLETE, Stage.PROCESS)


@pytest.fixture
def stubbed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    config = SimpleNamespace(
        settings=SimpleNamespace(
            presets={"bhd": RunPreset(trackers=("BHD",), screenshot_count=6)},
            general=SimpleNamespace(working_dir=tmp_path, log_level=LogFileLevel.INFO),
        )
    )
    monkeypatch.setattr(cli_main, "load_config", lambda *_a, **_k: config)
    monkeypatch.setattr(cli_main, "Workflow", _Workflow)
    _Workflow.started, _Workflow.resumed = [], []
    return config


def _run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(["--no-input", *argv], out, err)
    return code, out.getvalue(), err.getvalue()


@pytest.mark.usefixtures("stubbed")
def test_upload_fills_from_the_preset_and_runs_unattended_without_a_terminal() -> None:
    code, _out, err = _run(
        "upload",
        "x.mkv",
        "--preset",
        "bhd",
        "--screenshots",
        "3",
        "--answer",
        "rename=yes",
    )

    request, answers = _Workflow.started[0]
    assert code == ExitCode.OK
    assert request.trackers == ("BHD",)
    assert request.screenshot_count == 3
    assert request.preset == "bhd"
    assert request.mode is AutomationMode.UNATTENDED
    assert answers == {"rename": True}
    assert "unattended" in err


@pytest.mark.usefixtures("stubbed")
def test_an_unknown_preset_is_an_error() -> None:
    code, _out, err = _run("upload", "x.mkv", "--preset", "nope")

    assert code == ExitCode.FAILED
    assert "no preset named 'nope'" in err


def test_jobs_answer_resumes_with_the_answer(
    stubbed: SimpleNamespace, tmp_path: Path
) -> None:
    from nfoforge.backend.jobs import build_job, save_job
    from nfoforge.backend.jobs.models import JobSummary

    job = build_job(name="Waiting", summary=JobSummary(), context={})
    job.state = JobState.WAITING_FOR_INPUT
    job.pending_decision = PICK.to_dict()
    path = save_job(job, tmp_path)

    code, out, _err = _run("jobs", "list", "--waiting")
    assert code == ExitCode.OK
    assert path.name in out

    code, out, _err = _run("jobs", "show", path.name[:6])
    assert "waiting on [search_result]" in out

    code, _out, _err = _run("jobs", "answer", path.name, "2")
    assert code == ExitCode.OK
    # held to its shape: one of the options, which are strings
    assert _Workflow.resumed == [(path, {"search_result": "2"})]


@pytest.mark.usefixtures("stubbed")
def test_jobs_answer_needs_a_value_without_a_terminal(tmp_path: Path) -> None:
    from nfoforge.backend.jobs import build_job, save_job
    from nfoforge.backend.jobs.models import JobSummary

    job = build_job(name="Waiting", summary=JobSummary(), context={})
    job.pending_decision = PICK.to_dict()
    path = save_job(job, tmp_path)

    code, _out, err = _run("jobs", "answer", path.name)

    assert code == ExitCode.FAILED
    assert "nobody to ask" in err


def test_an_unmigrated_data_folder_is_refused_naming_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # a source checkout and a release use different data folders, so the
    # message has to say which one it means
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("NFOFORGE_DATA_DIR", str(data))

    with pytest.raises(CliError, match="one-time migration") as refused:
        cli_app.load_config("testing")

    assert str(data) in str(refused.value)


@pytest.mark.parametrize("argv", [["setup", "--no-import"], ["config", "check"]])
def test_missing_saved_folder_is_refused_before_any_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    from nfoforge.config.paths import (
        DATA_DIR_ENV_VAR,
        DataLocation,
        write_data_location,
    )

    monkeypatch.delenv(DATA_DIR_ENV_VAR, raising=False)
    missing = tmp_path / "unplugged"
    write_data_location(DataLocation(data_dir=missing))
    err = io.StringIO()

    assert main(argv, out=io.StringIO(), err=err) == ExitCode.FAILED
    assert "--data-dir PATH" in err.getvalue()
    assert str(missing) in err.getvalue()
    assert not missing.exists()


def test_the_prompter_takes_screenshot_picks_within_the_limits() -> None:
    pick = Decision(
        DecisionKind.SCREENSHOT_PICK,
        "Pick",
        context={"candidates": 6, "comparison": True, "minimum": 4, "maximum": 8},
    )
    assert _ask(pick, "\n") == "auto"
    assert _ask(pick, "9\n1\n1-5\n5,2\n") == "2,5"  # off the end, too few, too many
    assert _ask(pick, "") is DECLINED


def test_comparison_and_review_arguments() -> None:
    args = build_parser().parse_args(
        [
            "upload",
            "x.mkv",
            "--source",
            "src.mkv",
            "--script",
            "enc.vpy",
            "--review-screenshots",
        ]
    )

    assert args.comparison_source == Path("src.mkv")
    assert args.comparison_script == Path("enc.vpy")
    assert args.review_screenshots is True


def test_jobs_answer_refuses_an_answer_that_does_not_fit(
    stubbed: SimpleNamespace, tmp_path: Path
) -> None:
    from nfoforge.backend.jobs import build_job, save_job
    from nfoforge.backend.jobs.models import JobSummary

    job = build_job(name="Waiting", summary=JobSummary(), context={})
    job.state = JobState.WAITING_FOR_INPUT
    job.pending_decision = PICK.to_dict()
    path = save_job(job, tmp_path)

    code, out, _err = _run("jobs", "show", path.name)
    assert "answer: one of the options below" in out

    code, _out, err = _run("jobs", "answer", path.name, "7")

    assert code == ExitCode.FAILED
    assert "Not an answer to search_result" in err
    assert _Workflow.resumed == []


def test_plugin_options_are_given_as_key_value_pairs() -> None:
    args = build_parser().parse_args(
        ["upload", "x", "--plugin-opt", "root=/srv/a", "--plugin-opt", "logs=/l"]
    )
    assert args.plugin_opt == ["root=/srv/a", "logs=/l"]


@pytest.mark.usefixtures("stubbed")
def test_upload_passes_plugin_options_into_the_request() -> None:
    code, _out, _err = _run(
        "upload", "x.mkv", "--trackers", "AITHER", "--plugin-opt", "root=/srv/a"
    )

    assert code == ExitCode.OK
    request, _answers = _Workflow.started[-1]
    assert request.plugin_options == {"root": "/srv/a"}


@pytest.mark.usefixtures("stubbed")
def test_release_notes_are_given_as_text_or_in_a_file(tmp_path: Path) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("Line one\nLine two", encoding="utf-8")
    upload = ("upload", "x.mkv", "--trackers", "AITHER", "--release-notes")

    assert _run(*upload, "New audio.")[0] == ExitCode.OK
    assert _Workflow.started[-1][0].release_notes == "New audio."
    assert _run(*upload, f"@{notes}")[0] == ExitCode.OK
    assert _Workflow.started[-1][0].release_notes == "Line one\nLine two"

    code, _out, err = _run(*upload, f"@{tmp_path / 'gone.txt'}")
    assert code == ExitCode.FAILED
    assert "release notes" in err


@pytest.mark.usefixtures("stubbed")
def test_the_encodes_log_is_read_from_a_file(tmp_path: Path) -> None:
    log = tmp_path / "x264.log"
    log.write_text("x264 [info]: frame I:2\nencoded 9 frames", encoding="utf-8")
    upload = ("upload", "x.mkv", "--trackers", "AITHER")
    assert _run(*upload, "--encode-log", str(log))[0] == ExitCode.OK
    given = _Workflow.started[-1][0].encode_logs
    assert given == "x264 [info]: frame I:2\nencoded 9 frames"
    assert _run(*upload)[0] == ExitCode.OK
    assert _Workflow.started[-1][0].encode_logs is None

    log.write_text("nothing", encoding="utf-8")
    code, _out, err = _run(*upload, "--encode-log", str(log))
    assert code == ExitCode.FAILED
    assert "no x264 or x265 statistics" in err


def _plugin_question(shape: DecisionShape, **kwargs: Any) -> Decision:
    return Decision(
        DecisionKind.PLUGIN,
        "Question?",
        subject=plugin_subject("demo", "q"),
        shape=shape,
        **kwargs,
    )


def test_the_prompter_asks_each_shape() -> None:
    multi = _plugin_question(
        DecisionShape.MULTI, options=("a", "b", "c"), context={"minimum": 2}
    )
    assert _ask(multi, "1\n4\n1,3\n") == ["a", "c"]
    assert _ask(multi, "q\n") is DECLINED

    text = _plugin_question(DecisionShape.TEXT)
    assert _ask(text, "\nhello\n") == "hello"

    fields = _plugin_question(
        DecisionShape.FIELDS,
        context={
            "fields": [
                Field("key", "API key", FieldKind.SECRET).to_dict(),
                Field("root", required=False, default="/srv").to_dict(),
            ]
        },
    )
    assert _ask(fields, "\nabc\n\n") == {"key": "abc", "root": "/srv"}

    mapping = _plugin_question(
        DecisionShape.MAPPING,
        options=("x.flac", "y.flac"),
        context={"rows": ["track 1", "track 2"], "optional": True},
    )
    assert _ask(mapping, "3\n2\n\n") == {"track 1": "y.flac", "track 2": None}

    choice = _plugin_question(
        DecisionShape.CHOICE,
        options=("v1", "v2"),
        context={"labels": {"v1": "Version one", "v2": "Version two"}},
    )
    out = io.StringIO()
    assert TerminalPrompter(io.StringIO("2\n"), out)(choice) == "v2"
    assert "Version two" in out.getvalue()


# --------------------------------------------------------------------------
# the full-screen interface, stubbed
# --------------------------------------------------------------------------
@pytest.fixture
def at_terminal(
    monkeypatch: pytest.MonkeyPatch, stubbed: SimpleNamespace
) -> SimpleNamespace:
    """A terminal, and a full-screen interface that answers with `answer`."""
    from nfoforge.cli.tui import app as tui_app
    from nfoforge.core.workflow.events import CollectingSink

    seen = SimpleNamespace(asked=[], answer="2", interrupted=False, config=stubbed)

    def run_in_tui(_title: str, job: Any, **_kwargs: Any) -> tui_app.TuiOutcome[Any]:
        def ask(decision: Decision) -> Any:
            seen.asked.append(decision.id)
            return seen.answer

        outcome: tui_app.TuiOutcome[Any] = tui_app.TuiOutcome(
            notices=[LogLine("careful", LogLevel.WARNING)]
        )
        if seen.interrupted:
            outcome.interrupted = True
            return outcome
        outcome.result = job(ask, CollectingSink())
        outcome.ended = True
        return outcome

    monkeypatch.setattr(cli_main, "is_interactive", lambda **_k: True)
    monkeypatch.setattr(tui_app, "run_in_tui", run_in_tui)
    return seen


def _run_at_terminal(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), out, err)
    return code, out.getvalue(), err.getvalue()


def _waiting_job(tmp_path: Path) -> Path:
    from nfoforge.backend.jobs import build_job, save_job
    from nfoforge.backend.jobs.models import JobSummary

    job = build_job(name="Waiting", summary=JobSummary(), context={})
    job.state = JobState.WAITING_FOR_INPUT
    job.pending_decision = PICK.to_dict()
    return save_job(job, tmp_path)


def test_upload_at_a_terminal_opens_the_full_screen_interface(
    at_terminal: SimpleNamespace,
) -> None:
    code, _out, err = _run_at_terminal("upload", "x.mkv", "--trackers", "BHD")

    assert code == ExitCode.OK
    request, _answers = _Workflow.started[0]
    assert request.mode is AutomationMode.INTERACTIVE
    # its warnings stay in the terminal once the screen is gone
    assert "warning: careful" in err


def test_plain_keeps_the_line_prompter(at_terminal: SimpleNamespace) -> None:
    code, _out, err = _run_at_terminal(
        "--plain", "upload", "x.mkv", "--trackers", "BHD"
    )

    assert code == ExitCode.OK
    assert _Workflow.started
    assert "careful" not in err


def test_without_textual_questions_are_asked_line_by_line(
    at_terminal: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nfoforge.cli import tui

    monkeypatch.setattr(tui, "available", lambda: False)
    code, _out, err = _run_at_terminal("upload", "x.mkv", "--trackers", "BHD")

    assert code == ExitCode.OK
    assert "line by line" in err
    assert "careful" not in err


def test_leaving_the_interface_mid_run_is_an_interruption(
    at_terminal: SimpleNamespace,
) -> None:
    at_terminal.interrupted = True
    code, _out, err = _run_at_terminal("upload", "x.mkv", "--trackers", "BHD")

    assert code == 130
    assert "interrupted" in err


def test_jobs_answer_without_a_value_asks_in_the_interface(
    at_terminal: SimpleNamespace, tmp_path: Path
) -> None:
    path = _waiting_job(tmp_path)

    code, _out, _err = _run_at_terminal("jobs", "answer", path.name)

    assert code == ExitCode.OK
    assert at_terminal.asked == ["search_result"]
    assert _Workflow.resumed == [(path, {"search_result": "2"})]


def test_jobs_answer_declined_in_the_interface_resumes_nothing(
    at_terminal: SimpleNamespace, tmp_path: Path
) -> None:
    path = _waiting_job(tmp_path)
    at_terminal.answer = DECLINED

    code, _out, err = _run_at_terminal("jobs", "answer", path.name)

    assert code == ExitCode.FAILED
    assert "No answer was given" in err
    assert _Workflow.resumed == []
