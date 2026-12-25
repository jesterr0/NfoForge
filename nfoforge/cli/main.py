"""`nfoforge`: run NfoForge's workflow from a terminal.

    nfoforge upload PATH --trackers ATH,HUNO
    nfoforge upload PATH --preset bhd-encode --mode unattended
    nfoforge search PATH
    nfoforge trackers
    nfoforge jobs list
    nfoforge jobs answer JOB 2

Every command reads the same config profiles the web UI uses, read-only.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import io
import json
import os
from pathlib import Path
import sys
from typing import Any, TextIO, cast

from nfoforge.backend.jobs import JobListing, load_job
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.backend.utils.encode_log import EncodeLogError, read_encode_log
from nfoforge.cli import completion, manage, plugins, serve, tui
from nfoforge.cli.app import (
    PROGRAM,
    CliError,
    choose_profile,
    load_config,
    require_data_folder_ready,
)
from nfoforge.cli.console import ConsoleSink, TerminalPrompter, is_interactive
from nfoforge.cli.edit import edit_profile, find_editor, run_editor
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.cli.review_server import DEFAULT_PORT
from nfoforge.cli.setup import SetupOptions, run_setup
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import DATA_DIR_OPTION, data_location_problems, default_paths
from nfoforge.core.config_check import (
    Severity,
    check_profile,
    trackers_to_check,
)
from nfoforge.core.listings import (
    JobAmbiguous,
    JobNotFound,
    find_job as find_listed_job,
    group_work,
    preset_settings,
    profile_jobs,
    search_release,
    tracker_rows,
)
from nfoforge.core.log_files import clean_up_old_logs
from nfoforge.core.workflow.answers import (
    AnswerError,
    check_answer,
    fields_of,
    label_of,
    rows_of,
)
from nfoforge.core.workflow.decisions import DECLINED, Decision, DecisionShape
from nfoforge.core.workflow.engine import Workflow, WorkflowResult
from nfoforge.core.workflow.events import EventSink, LogLevel
from nfoforge.core.workflow.presets import PresetError, build_request, find_preset
from nfoforge.core.workflow.review import review_text
from nfoforge.core.workflow.steps import WorkflowError
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.exceptions import ConfigError, ProfileMigrationRequired
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.version import __version__

_FAILED_OUTCOMES = {
    # the run ended before reaching it; only SKIPPED is a deliberate no
    TrackerRunOutcome.NOT_ATTEMPTED,
    TrackerRunOutcome.UPLOAD_FAILED,
    TrackerRunOutcome.INJECTION_FAILED,
    TrackerRunOutcome.MAY_HAVE_UPLOADED,
}

CONFIG_ENV_VAR = "NFOFORGE_CONFIG"
REVIEW_PORT_ENV_VAR = "NFOFORGE_REVIEW_PORT"
SWITCH_ENV_VARS = {
    "quiet": "NFOFORGE_QUIET",
    "no_input": "NFOFORGE_NO_INPUT",
    "plain": "NFOFORGE_PLAIN",
}
"""The options that are only on or off, and the variable that turns each on."""

_SWITCH_VALUES = {
    "1": True,
    "true": True,
    "yes": True,
    "on": True,
    "0": False,
    "false": False,
    "no": False,
    "off": False,
}


# --------------------------------------------------------------------------
# arguments
# --------------------------------------------------------------------------
def _apply_environment(args: argparse.Namespace) -> None:
    """Fill the global options not given on the command line from their
    variables."""
    if args.config is None:
        args.config = os.environ.get(CONFIG_ENV_VAR, "").strip() or None
    if args.review_port is None:
        value = os.environ.get(REVIEW_PORT_ENV_VAR, "").strip()
        try:
            args.review_port = int(value) if value else DEFAULT_PORT
        except ValueError:
            raise CliError(
                f"{REVIEW_PORT_ENV_VAR} must be a port number, not {value!r}"
            ) from None
    for option, name in SWITCH_ENV_VARS.items():
        value = os.environ.get(name, "").strip()
        if getattr(args, option) or not value:
            continue
        if value.lower() not in _SWITCH_VALUES:
            raise CliError(f"{name} must be true or false, not {value!r}")
        setattr(args, option, _SWITCH_VALUES[value.lower()])


def _pairs(values: Sequence[str] | None, option: str) -> dict[str, str]:
    """`NAME=VALUE` arguments as a dict."""
    pairs: dict[str, str] = {}
    for item in values or ():
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise CliError(f"{option} expects NAME=VALUE, got {item!r}")
        pairs[name.strip()] = value
    return pairs


def parse_answer(text: str) -> Any:
    """An answer typed on the command line: yes/no, JSON, or plain text."""
    lowered = text.strip().lower()
    if lowered in {"y", "yes"}:
        return True
    if lowered in {"n", "no"}:
        return False
    try:
        return json.loads(text)
    except ValueError:
        return text


_ANSWER_FORMS = {
    DecisionShape.CONFIRM: "yes or no",
    DecisionShape.CHOICE: "one of the options below",
    DecisionShape.MULTI: "a JSON list of options below, or them comma-separated",
    DecisionShape.TEXT: "a value",
    DecisionShape.IMAGES: "screenshot numbers, e.g. 1,4,7, or auto",
    DecisionShape.REVIEW: "yes, or the trackers to upload to, e.g. ATH,LST",
}


def _answer_form(decision: Decision) -> str:
    """How an answer to `decision` is written on the command line."""
    shape = decision.answer_shape
    if shape is DecisionShape.FIELDS:
        names = ", ".join(
            f'"{item.name}": "..."' + ("" if item.required else " (optional)")
            for item in fields_of(decision)
        )
        return f"a JSON object: {{{names}}}"
    if shape is DecisionShape.MAPPING:
        rows = ", ".join(f'"{row}": ...' for row in rows_of(decision))
        return f"a JSON object of each row to its answer: {{{rows}}}"
    return _ANSWER_FORMS.get(shape, "a value")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="Run NfoForge from a terminal, using the same config "
        "profiles the web UI uses.",
    )
    parser.add_argument("--version", action="version", version=str(__version__))
    parser.add_argument(
        "-c",
        "--config",
        metavar="PROFILE",
        help=f"Config profile to use (or ${CONFIG_ENV_VAR}).",
    )
    # read by the launcher before anything is imported; declared here for help
    # and so it is accepted
    parser.add_argument(
        DATA_DIR_OPTION,
        metavar="PATH",
        help="Use this data folder (profiles, templates, plugins, jobs) instead "
        "of the usual one.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help=f"Report only the outcome (or ${SWITCH_ENV_VARS['quiet']}=true).",
    )
    parser.add_argument(
        "--no-input",
        action="store_true",
        help="Never ask anything, even at a terminal: rehearses a scheduled run "
        f"(or ${SWITCH_ENV_VARS['no_input']}=true).",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Ask questions line by line instead of in the full-screen interface "
        f"(or ${SWITCH_ENV_VARS['plain']}=true).",
    )
    parser.add_argument(
        "--review-port",
        type=int,
        metavar="PORT",
        help="Serve the screenshot review page on this local port when it cannot "
        f"be opened here, e.g. over SSH (default {DEFAULT_PORT}, or "
        f"${REVIEW_PORT_ENV_VAR}).",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    upload = commands.add_parser(
        "upload", help="Take a release from a path all the way to its trackers."
    )
    upload.add_argument(
        "path",
        type=Path,
        metavar="PATH",
        help="File, folder, full disc folder, or disc image (.iso).",
    )
    upload.add_argument("--preset", metavar="NAME", help="Fill options from a preset.")
    upload.add_argument(
        "--trackers",
        metavar="A,B",
        help="Trackers to upload to, by short code or name, e.g. TL,BHD "
        "(required unless a preset names them).",
    )
    upload.add_argument(
        "--mode",
        choices=[str(mode) for mode in AutomationMode],
        help="What to do at a question: ask (interactive, the default at a "
        "terminal), save the job to answer later (safe), or stop (unattended).",
    )
    ids = upload.add_argument_group("identifying the release")
    ids.add_argument("--tmdb-id", metavar="ID")
    ids.add_argument("--imdb-id", metavar="ID")
    ids.add_argument("--tvdb-id", metavar="ID")
    ids.add_argument("--mal-id", metavar="ID", help="Its MyAnimeList ID, for anime.")
    ids.add_argument(
        "--year", type=int, metavar="YEAR", help="The year to use instead of TMDB's."
    )
    ids.add_argument("--season", type=int, metavar="N")
    ids.add_argument("--episode", type=int, metavar="N")
    ids.add_argument(
        "--playlist",
        metavar="ID",
        help="For a full disc with several main candidates: the playlist "
        "(Blu-ray, e.g. 00800) or title set (DVD, e.g. 02) to release.",
    )
    ids.add_argument(
        "--region",
        metavar="CODE",
        help="For a full disc: its region (e.g. GBR), when the name does not say.",
    )
    ids.add_argument(
        "--distributor",
        metavar="NAME",
        help="For a full disc: its distributor (e.g. Criterion).",
    )
    naming = upload.add_argument_group("renaming and tokens")
    rename = naming.add_mutually_exclusive_group()
    rename.add_argument(
        "--rename",
        dest="rename",
        action="store_true",
        default=None,
        help="Rename the files (confirms the rename).",
    )
    rename.add_argument(
        "--no-rename", dest="rename", action="store_false", help="Keep file names."
    )
    naming.add_argument("--filename-token", metavar="TEMPLATE")
    naming.add_argument(
        "--override",
        action="append",
        metavar="NAME=VALUE",
        help="Force a file/title token's value. Repeatable.",
    )
    naming.add_argument(
        "--token",
        action="append",
        metavar="NAME=VALUE",
        help="Answer an NFO template's prompt token. Repeatable.",
    )
    naming.add_argument(
        "--release-notes",
        metavar="TEXT",
        help="Notes for the release_notes token of its NFOs; @FILE reads them "
        "from a file.",
    )
    naming.add_argument(
        "--encode-log",
        metavar="FILE",
        help="The encode's log for the encode_logs token of its NFOs: a log with "
        "x264 or x265's statistics (StaxRip's, FFmpeg's, ...) or a VideoForge job "
        "record. Left out, VideoForge's record of the file is looked for.",
    )
    naming.add_argument(
        "--fill-request",
        action="append",
        metavar="TRACKER=REQUEST",
        help="The request on a tracker's site that this upload fills: its number "
        "or its page's address. Repeatable.",
    )
    shots = upload.add_argument_group("screenshots")
    shots_mode = shots.add_mutually_exclusive_group()
    shots_mode.add_argument(
        "--screenshots", type=int, metavar="N", dest="screenshot_count"
    )
    shots_mode.add_argument("--screenshot-dir", type=Path, metavar="DIR")
    shots_mode.add_argument("--no-screenshots", action="store_true", default=None)
    shots.add_argument(
        "--image-host", metavar="NAME", help='e.g. "Pixhost", or "Disabled".'
    )
    shots.add_argument(
        "--source",
        type=Path,
        metavar="FILE",
        dest="comparison_source",
        help="The source the release was encoded from: screenshots become "
        "source/encode comparisons.",
    )
    shots.add_argument(
        "--script",
        type=Path,
        metavar="FILE",
        dest="comparison_script",
        help="The encode's script, for the comparison's crop and resize.",
    )
    shots.add_argument(
        "--review-screenshots",
        action="store_true",
        default=None,
        help="Pick the screenshots from a review page (review.html beside "
        "them) instead of automatically.",
    )
    upload.add_argument(
        "--plugin-opt",
        action="append",
        metavar="KEY=VALUE",
        help="A setting for the profile's input plugin, e.g. a folder it reads "
        "from. Repeatable. Never a password or key: shells keep a history.",
    )
    safety = upload.add_argument_group("safety")
    safety.add_argument("--skip-dupe-check", action="store_true", default=None)
    safety.add_argument(
        "--review",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Show each tracker's title, NFO and possible duplicates, and wait "
        "for a yes, before anything is sent.",
    )
    safety.add_argument("--no-inject", action="store_true", default=None)
    safety.add_argument(
        "--dry-run",
        action="store_true",
        help="Work everything out and report it; rename, generate and upload nothing.",
    )
    safety.add_argument(
        "--answer",
        action="append",
        metavar="ID=VALUE",
        help="Answer a question in advance, by decision id. Repeatable.",
    )

    setup = commands.add_parser(
        "setup",
        help="Prepare the data folder and profiles, before the first use and "
        "after an update. Safe to run again.",
    )
    source = setup.add_mutually_exclusive_group()
    source.add_argument(
        "--import-from",
        type=Path,
        metavar="PATH",
        help="Import settings from this previous NfoForge installation.",
    )
    source.add_argument(
        "--no-import",
        action="store_true",
        help="Start fresh instead of importing a previous installation.",
    )
    setup.add_argument(
        "--update-templates",
        action="store_true",
        help="Update templates that use renamed tokens, without asking.",
    )

    config = commands.add_parser(
        "config", help="Where settings are kept, and whether a profile is ready."
    )
    config_commands = config.add_subparsers(
        dest="config_command", metavar="ACTION", required=True
    )
    config_commands.add_parser(
        "path", help="Where the data folder, profiles, templates and plugins are."
    )
    config_commands.add_parser(
        "edit",
        help="Open the profile in your editor ($VISUAL or $EDITOR), and check "
        "it still loads when you close it.",
    )
    manage.add_config_parsers(config_commands)
    config_check = config_commands.add_parser(
        "check", help="Check the profile is ready to upload, reporting every problem."
    )
    config_check.add_argument(
        "--trackers",
        metavar="A,B",
        help="Check these trackers (default: those the presets name, and every "
        "tracker with a credential set).",
    )

    commands.add_parser(
        "trackers",
        help="The profile's trackers: the code to name each by, and whether it "
        "is set up.",
    )
    commands.add_parser("presets", help="The profile's presets and what each sets.")

    commands.add_parser(
        "claims",
        help="Your claims and the open requests on the group's Enc0re sites.",
    )

    search = commands.add_parser("search", help="Show what TMDB matches a release.")
    search.add_argument("path", type=Path, metavar="PATH")
    search.add_argument(
        "--query", help="Search for this instead of the inferred title."
    )

    jobs = commands.add_parser("jobs", help="List, inspect and resume saved jobs.")
    job_commands = jobs.add_subparsers(
        dest="jobs_command", metavar="ACTION", required=True
    )
    job_list = job_commands.add_parser("list", help="Saved jobs, newest first.")
    job_list.add_argument(
        "--waiting", action="store_true", help="Only jobs waiting for input."
    )
    job_show = job_commands.add_parser(
        "show", help="One job, and what it is waiting on."
    )
    job_show.add_argument("job", metavar="JOB")
    job_answer = job_commands.add_parser(
        "answer", help="Answer the question a job stopped at, and resume it."
    )
    job_answer.add_argument("job", metavar="JOB")
    job_answer.add_argument(
        "value", nargs="?", help="The answer. Asked for at a terminal when left out."
    )
    job_resume = job_commands.add_parser(
        "resume", help="Resume a waiting or failed job."
    )
    job_resume.add_argument("job", metavar="JOB")
    job_resume.add_argument("--answer", action="append", metavar="ID=VALUE")

    manage.add_job_parser(job_commands)
    manage.add_clear_parser(commands)

    plugins.add_parser(commands)
    serve.add_parser(commands)

    shell = commands.add_parser(
        "completion", help="Print a script that completes commands with Tab."
    )
    shell.add_argument("shell", choices=completion.SHELLS)
    return parser


# --------------------------------------------------------------------------
# reporting a run
# --------------------------------------------------------------------------
def _job_id(path: Path | None) -> str:
    return path.name if path else "?"


def report(
    result: WorkflowResult,
    out: TextIO,
    err: TextIO,
    shown_errors: set[str] | frozenset[str] = frozenset(),
) -> ExitCode:
    """Say how a run ended, and the exit code that goes with it.

    `shown_errors` were already printed as the run went; they are not
    repeated.
    """
    for tracker, outcome in result.outcomes.items():
        out.write(f"{tracker}: {str(outcome.name).replace('_', ' ').lower()}\n")

    if result.state is JobState.WAITING_FOR_INPUT:
        decision = result.decision
        job = _job_id(result.job_path)
        err.write(f"Waiting for input: {decision.prompt if decision else ''}\n")
        if decision and decision.options:
            for option in decision.options:
                err.write(f"  {option}: {decision.context.get(option, option)}\n")
        err.write(
            f"Saved as job {job}. Answer it with: {PROGRAM} jobs answer {job} VALUE\n"
        )
        return ExitCode.WAITING

    if result.state is JobState.FAILED:
        if result.error not in shown_errors:
            err.write(f"error: {result.error}\n")
        if result.job_path is not None:
            job = _job_id(result.job_path)
            err.write(f"Saved as failed job {job}.\n")
            if result.decision is not None:
                err.write(f"Answer it with: {PROGRAM} jobs answer {job} VALUE\n")
        return ExitCode.REFUSED if result.decision is not None else ExitCode.FAILED

    # a partial run is archived too, and its id is how the rest gets added
    if result.job_path is not None:
        out.write(f"Archived as job {_job_id(result.job_path)}.\n")
    if any(outcome in _FAILED_OUTCOMES for outcome in result.outcomes.values()):
        return ExitCode.PARTIAL
    return ExitCode.OK


def _use_tui(args: argparse.Namespace, interactive: bool, err: TextIO) -> bool:
    """Whether this run's questions go to the full-screen interface."""
    if not interactive or args.plain:
        return False
    if tui.available():
        return True
    err.write(f"note: {tui.MISSING}\n")
    return False


def _in_tui[T](
    title: str,
    job: Callable[[Callable[[Decision], Any], EventSink], T],
    err: TextIO,
    review_port: int = DEFAULT_PORT,
) -> tuple[T, set[str]]:
    """Run `job` in the full-screen interface.

    The screen is gone once it returns, so the run's warnings and errors are
    printed again here, where they stay in the terminal. Returns what `job`
    returned and the errors already printed.
    """
    from nfoforge.cli.tui.app import run_in_tui

    outcome = run_in_tui(title, job, review_port=review_port)
    for line in outcome.notices:
        err.write(f"{line.level}: {line.message}\n")
    if outcome.interrupted:
        raise KeyboardInterrupt
    if outcome.error is not None:
        raise outcome.error
    shown = {line.message for line in outcome.notices if line.level is LogLevel.ERROR}
    # it ended without raising, so it returned
    return cast("T", outcome.result), shown


def _workflow(
    config: ConfigManager,
    args: argparse.Namespace,
    out: TextIO,
    err: TextIO,
    interactive: bool,
) -> tuple[Workflow, ConsoleSink]:
    sink = ConsoleSink(out, err, quiet=args.quiet)
    ask = (
        TerminalPrompter(sys.stdin, out, review_port=args.review_port)
        if interactive
        else None
    )
    return Workflow(config, sink=sink, ask=ask), sink


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def _disc_overrides(args: argparse.Namespace) -> dict[str, str]:
    """`--region` and `--distributor`, as the token overrides they are."""
    given = {"region": args.region, "distributor": args.distributor}
    return {name: value.strip() for name, value in given.items() if value}


def _release_notes(text: str | None) -> str | None:
    """`--release-notes`: the notes themselves, or `@FILE` holding them."""
    if not text or not text.startswith("@"):
        return text
    try:
        return Path(text[1:]).expanduser().read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise CliError(f"Could not read the release notes: {error}") from error


def _encode_log(path: str | None) -> str | None:
    if not path:
        return None
    try:
        return read_encode_log(Path(path).expanduser())
    except EncodeLogError as error:
        raise CliError(str(error)) from error


def cmd_upload(
    args: argparse.Namespace, config: ConfigManager, out: TextIO, err: TextIO
) -> ExitCode:
    preset = find_preset(config.settings, args.preset) if args.preset else None
    given: dict[str, Any] = {
        "path": args.path,
        "trackers": tuple(t.strip() for t in args.trackers.split(",") if t.strip())
        if args.trackers
        else None,
        "mode": AutomationMode(args.mode) if args.mode else None,
        "tmdb_id": args.tmdb_id,
        "imdb_id": args.imdb_id,
        "tvdb_id": args.tvdb_id,
        "mal_id": args.mal_id,
        "year": args.year,
        "season": args.season,
        "episode": args.episode,
        "playlist": args.playlist,
        "rename": args.rename,
        "filename_token": args.filename_token,
        "token_overrides": _disc_overrides(args) | _pairs(args.override, "--override")
        or None,
        "prompt_tokens": _pairs(args.token, "--token") or None,
        "plugin_options": _pairs(args.plugin_opt, "--plugin-opt") or None,
        "release_notes": _release_notes(args.release_notes),
        "encode_logs": _encode_log(args.encode_log),
        "screenshot_count": args.screenshot_count,
        "screenshot_dir": args.screenshot_dir,
        "no_screenshots": args.no_screenshots,
        "image_host": args.image_host,
        "tracker_requests": _pairs(args.fill_request, "--fill-request") or None,
        "comparison_source": args.comparison_source,
        "comparison_script": args.comparison_script,
        "review_screenshots": args.review_screenshots,
        "skip_dupe_check": args.skip_dupe_check,
        "review": args.review,
        "no_inject": args.no_inject,
        "dry_run": args.dry_run or None,
    }
    request = build_request(given, preset, preset_name=args.preset)

    interactive = is_interactive(no_input=args.no_input)
    if request.mode is AutomationMode.INTERACTIVE and not interactive:
        err.write("note: nobody can be asked here, so this run is unattended\n")
        request = build_request(
            {**given, "mode": AutomationMode.UNATTENDED},
            preset,
            preset_name=args.preset,
        )

    answers = {
        key: parse_answer(value)
        for key, value in _pairs(args.answer, "--answer").items()
    }
    if _use_tui(args, interactive, err):
        result, shown = _in_tui(
            str(args.path),
            lambda ask, sink: Workflow(config, sink=sink, ask=ask).start(
                request, answers
            ),
            err,
            args.review_port,
        )
        return report(result, out, err, shown)

    workflow, sink = _workflow(config, args, out, err, interactive)
    result = workflow.start(request, answers)
    sink.finish()
    return report(result, out, err, sink.shown_errors)


def cmd_search(
    args: argparse.Namespace, config: ConfigManager, out: TextIO, _err: TextIO
) -> ExitCode:
    try:
        result = search_release(config, args.path.expanduser(), args.query)
    except WorkflowError as error:
        raise CliError(str(error)) from error
    query = result.query
    out.write(f"TMDB results for {query!r}:\n")
    if not result.results:
        out.write("  none\n")
        return ExitCode.FAILED
    for key, item in result.results.items():
        marker = "*" if key == result.preferred_result_key else " "
        year = item.get("year") or "????"
        out.write(
            f" {marker} tmdb {item.get('tmdb_id') or key:<9} {item.get('title')} ({year}) "
            f"[{item.get('media_type')}]\n"
        )
    out.write("* closest title and year match\n")
    return ExitCode.OK


def find_job(config: ConfigManager, reference: str) -> JobListing:
    """A job by its id, or an unambiguous start of one."""
    try:
        return find_listed_job(profile_jobs(config), reference)
    except JobNotFound:
        raise CliError(
            f"No job {reference!r} in this profile. See: {PROGRAM} jobs list"
        ) from None
    except JobAmbiguous as error:
        raise CliError(str(error)) from None


def cmd_jobs(
    args: argparse.Namespace, config: ConfigManager, out: TextIO, err: TextIO
) -> ExitCode:
    action = args.jobs_command
    if action == "list":
        listings = [
            job
            for job in profile_jobs(config)
            if not args.waiting or job.state is JobState.WAITING_FOR_INPUT
        ]
        if not listings:
            out.write("No saved jobs.\n")
        for job in listings:
            out.write(
                f"{job.path.name}  {job.state:<17}  {job.created_at[:16]}  {job.name}\n"
            )
        return ExitCode.OK

    if action == "delete":

        def ask(prompt: str) -> str:
            out.write(prompt)
            out.flush()
            return sys.stdin.readline()

        return manage.delete_jobs(
            [find_job(config, name) for name in args.job],
            out,
            yes=args.yes,
            ask=ask if is_interactive(no_input=args.no_input) else None,
        )

    job = find_job(config, args.job)
    saved = load_job(job.path)
    if action == "show":
        out.write(f"{saved.name}\n  id:    {job.path.name}\n  state: {saved.state}\n")
        if saved.stage:
            out.write(f"  stage: {saved.stage}\n")
        if saved.error:
            out.write(f"  error: {saved.error}\n")
        if saved.pending_decision:
            decision = Decision.from_dict(saved.pending_decision)
            waiting = saved.state is JobState.WAITING_FOR_INPUT
            label = "waiting on" if waiting else "stopped at"
            out.write(f"  {label} [{decision.id}]: {decision.prompt}\n")
            out.write(f"  answer: {_answer_form(decision)}\n")
            if decision.answer_shape is DecisionShape.REVIEW:
                out.write(f"\n{review_text(decision)}\n")
            for option in decision.options:
                out.write(f"    {option}: {label_of(decision, option)}\n")
            if decision.hint:
                out.write(f"  ({decision.hint})\n")
        return ExitCode.OK

    interactive = is_interactive(no_input=args.no_input)
    full_screen = _use_tui(args, interactive, err)
    answers: dict[str, Any] = {}
    if action == "answer":
        if not saved.pending_decision:
            raise CliError(f"Job {job.path.name} is not waiting on a question")
        decision = Decision.from_dict(saved.pending_decision)
        if args.value is None and full_screen:
            # the question, then the rest of the run, on the one screen
            def answer_and_resume(
                ask: Callable[[Decision], Any], sink: EventSink
            ) -> WorkflowResult | None:
                value = ask(decision)
                if value is DECLINED:
                    return None
                return Workflow(config, sink=sink, ask=ask).resume(
                    job.path, {decision.id: value}
                )

            result, shown = _in_tui(
                saved.name, answer_and_resume, err, args.review_port
            )
            if result is None:
                raise CliError("No answer was given")
            return report(result, out, err, shown)
        if args.value is not None:
            value: Any = parse_answer(args.value)
        elif interactive:
            value = TerminalPrompter(sys.stdin, out, review_port=args.review_port)(
                decision
            )
        else:
            raise CliError("Give the answer as VALUE; there is nobody to ask here")
        if value is DECLINED:
            raise CliError("No answer was given")
        try:
            value = check_answer(decision, value)
        except AnswerError as error:
            raise CliError(f"Not an answer to {decision.id}: {error}") from None
        answers[decision.id] = value
    else:
        answers = {
            key: parse_answer(value)
            for key, value in _pairs(args.answer, "--answer").items()
        }

    if full_screen:
        result, shown = _in_tui(
            saved.name,
            lambda ask, sink: Workflow(config, sink=sink, ask=ask).resume(
                job.path, answers
            ),
            err,
            args.review_port,
        )
        return report(result, out, err, shown)

    workflow, sink = _workflow(config, args, out, err, interactive)
    result = workflow.resume(job.path, answers)
    sink.finish()
    return report(result, out, err, sink.shown_errors)


def cmd_setup(args: argparse.Namespace, out: TextIO) -> ExitCode:
    """Runs without a profile: making one may be what it is for."""
    interactive = is_interactive(no_input=args.no_input)

    def ask(prompt: str) -> str:
        out.write(prompt)
        out.flush()
        return sys.stdin.readline()

    run_setup(
        SetupOptions(
            import_from=args.import_from,
            no_import=args.no_import,
            update_templates=args.update_templates,
        ),
        default_paths(),
        out,
        ask if interactive else None,
    )
    return ExitCode.OK


def cmd_config_path(args: argparse.Namespace, out: TextIO) -> ExitCode:
    """Runs without loading a profile, so it works before setup has."""
    paths = default_paths()
    try:
        profile: object = paths.user_configs / f"{choose_profile(args.config)}.toml"
    except CliError as error:
        profile = error
    rows = {
        "Data folder": paths.state_root,
        "Profiles": paths.user_configs,
        "Profile": profile,
        "Templates": paths.templates,
        "Plugins": paths.plugins,
        "Logs": paths.logs,
    }
    width = max(map(len, rows)) + 1
    for label, value in rows.items():
        out.write(f"{label + ':':<{width}} {value}\n")
    return ExitCode.OK


def _load_problem(profile: str) -> str | None:
    """Why the profile does not load, or None when it does."""
    try:
        ConfigManager(profile, read_only=True)
    except ConfigError as error:
        return str(error)
    except Exception as error:
        return f"{type(error).__name__}: {error}"
    return None


def cmd_config_edit(args: argparse.Namespace, out: TextIO, err: TextIO) -> ExitCode:
    """Runs without loading the profile first: fixing one that will not load
    is part of what it is for."""
    if not is_interactive(no_input=args.no_input):
        raise CliError("config edit needs a terminal to run your editor in")
    require_data_folder_ready()
    profile = choose_profile(args.config)
    path = default_paths().user_configs / f"{profile}.toml"
    try:
        ConfigManager(profile, read_only=True)
    except ProfileMigrationRequired as error:
        raise CliError(f"{error} Upgrade it first with: {PROGRAM} setup") from error
    except Exception:  # noqa: S110 - it is opened to be fixed
        pass
    editor = find_editor(os.environ)
    out.write(f"Opening {path} in {editor[0]}.\n")
    out.flush()

    def ask(prompt: str) -> str:
        out.write(prompt)
        out.flush()
        return sys.stdin.readline()

    outcome = edit_profile(
        path,
        open_editor=lambda target: run_editor(editor, target),
        load_problem=lambda: _load_problem(profile),
        backup=lambda original: _keep(path, original),
        ask=ask,
        out=out,
    )
    if not outcome.loads:
        return ExitCode.FAILED
    if outcome.changed:
        out.write("\n")
        cmd_config(args, load_config(profile, warn=_warner(err)), out, err)
    return ExitCode.OK


def _keep(path: Path, original: bytes) -> Path:
    copy = ConfigManager.backup_path(path)
    copy.write_bytes(original)
    return copy


def _warner(err: TextIO) -> Callable[[str], None]:
    def warn(text: str) -> None:
        err.write(f"warning: {text}\n")

    return warn


def cmd_config(
    args: argparse.Namespace, config: ConfigManager, out: TextIO, _err: TextIO
) -> ExitCode:
    """`config check`: every reason the profile could not upload, at once."""
    trackers_option = getattr(args, "trackers", None)
    named = (
        [name.strip() for name in trackers_option.split(",") if name.strip()]
        if trackers_option
        else None
    )
    trackers, _unknown = trackers_to_check(config.settings, named)
    out.write(f"Profile: {config.program.current_config}\n")
    if trackers:
        out.write(f"Trackers checked: {', '.join(t.short_name for t in trackers)}\n")

    findings = check_profile(config, named)
    for severity in (Severity.PROBLEM, Severity.WARNING):
        for finding in findings:
            if finding.severity is severity:
                out.write(f"{severity}: {finding}\n")

    problems = sum(finding.severity is Severity.PROBLEM for finding in findings)
    warnings = len(findings) - problems
    if problems:
        out.write(f"{problems} problem(s), {warnings} warning(s).\n")
        return ExitCode.FAILED
    out.write(f"No problems found{f', {warnings} warning(s)' if warnings else ''}.\n")
    return ExitCode.OK


def _table(rows: Sequence[Sequence[str]], out: TextIO) -> None:
    """`rows` in left-aligned columns, the first row as the heading."""
    widths = [max(len(row[col]) for row in rows) for col in range(len(rows[0]))]
    for row in rows:
        cells = (cell.ljust(width) for cell, width in zip(row, widths, strict=True))
        out.write("  ".join(cells).rstrip() + "\n")


def cmd_trackers(
    _args: argparse.Namespace, config: ConfigManager, out: TextIO, _err: TextIO
) -> ExitCode:
    """The profile's trackers, in its order, with the code that names each."""
    trackers = tracker_rows(config)
    rows = [("Code", "Tracker", "Uploads", "Credentials", "NFO template")]
    rows += [
        (
            row.code,
            row.name,
            "on" if row.uploads else "off",
            row.credentials,
            row.nfo_template or "-",
        )
        for row in trackers
    ]
    out.write(f"Profile: {config.program.current_config}\n\n")
    _table(rows, out)
    ready = [row for row in trackers if row.credentials == "set"]
    example = ",".join(row.code for row in (ready or trackers)[:2])
    out.write(
        f"\nName them by code: --trackers {example}"
        f". Check one is ready with: {PROGRAM} config check --trackers CODE\n"
    )
    return ExitCode.OK


def cmd_presets(
    _args: argparse.Namespace, config: ConfigManager, out: TextIO, _err: TextIO
) -> ExitCode:
    """Each preset, and the settings it gives (the rest come from the profile)."""
    presets = preset_settings(config)
    out.write(f"Profile: {config.program.current_config}\n")
    if not presets:
        out.write(
            "No presets. Add a [presets.NAME] table to the profile "
            f"(see: {PROGRAM} config path).\n"
        )
        return ExitCode.OK
    for name, given in presets.items():
        out.write(f"\n{name}\n")
        width = max(map(len, given), default=0) + 1
        for key, value in given.items():
            out.write(f"  {key + ':':<{width}} {value}\n")
        if not given:
            out.write("  (sets nothing)\n")
    out.write(f"\nUse one with: {PROGRAM} upload PATH --preset NAME\n")
    return ExitCode.OK


def cmd_claims(
    _args: argparse.Namespace, config: ConfigManager, out: TextIO, _err: TextIO
) -> ExitCode:
    """What the member has claimed, and what is asked for, on each site."""
    sites = group_work(config)
    if not sites:
        raise CliError(
            "No Enc0re site is set up. Add one in the web UI under Settings > Enc0re."
        )
    for site in sites:
        out.write(f"{site['name']}\n")
        if site["error"]:
            out.write(f"  {site['error']}\n\n")
            continue
        for title, last, rows in (
            ("Your claims", "Until", site["claims"]),
            ("Open requests", "Reward", site["requests"]),
        ):
            out.write(f"\n{title}: {len(rows) or 'none'}\n")
            if rows:
                _table(
                    [("Title", "Season", "Variant", last)]
                    + [
                        (
                            row["title"],
                            "-" if row["season"] is None else str(row["season"]),
                            row["variant"] or "-",
                            (row["expires"][:10] if last == "Until" else row["reward"])
                            or "-",
                        )
                        for row in rows
                    ],
                    out,
                )
        out.write("\n")
    failed = any(site["error"] for site in sites)
    return ExitCode.FAILED if failed else ExitCode.OK


COMMANDS = {
    "upload": cmd_upload,
    "trackers": cmd_trackers,
    "presets": cmd_presets,
    "claims": cmd_claims,
    "clear": manage.cmd_clear,
    "search": cmd_search,
    "jobs": cmd_jobs,
    "config": cmd_config,
}


def _never_fail_on_a_character(stream: TextIO | None) -> None:
    """Write a "?" for what the stream's encoding lacks, where Python would raise.

    On Windows a file or pipe gets the system's old code page, which has none of
    the symbols a plugin may report with, nor every title's letters. The encoding
    stays, as whatever reads the output expects it. stderr never raises.
    """
    if isinstance(stream, io.TextIOWrapper):
        stream.reconfigure(errors="replace")


def main(
    argv: Sequence[str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    if out is None:
        _never_fail_on_a_character(sys.stdout)
    stdout: TextIO = out or sys.stdout
    stderr: TextIO = err or sys.stderr
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "completion":
        # needs no data folder, and is read by the shell as it starts
        stdout.write(completion.script(parser, args.shell))
        return int(ExitCode.OK)

    def warn(text: str) -> None:
        stderr.write(f"warning: {text}\n")

    try:
        _apply_environment(args)
        if problems := data_location_problems():
            raise CliError(
                "Data folder unavailable: "
                + "; ".join(problems)
                + ". Restore the folder or use --data-dir PATH."
            )
        clean_up_old_logs(default_paths())
        if args.command == "setup":
            return int(cmd_setup(args, stdout))
        if args.command == "serve":
            return int(serve.cmd_serve(args, stdout))
        if args.command == "plugins":
            return int(plugins.cmd_plugins(args, stdout, stderr))
        if args.command == "config" and args.config_command == "path":
            return int(cmd_config_path(args, stdout))
        if args.command == "config" and args.config_command == "edit":
            return int(cmd_config_edit(args, stdout, stderr))
        if args.command == "config" and args.config_command == "get":
            return int(manage.cmd_get(args, stdout))
        if args.command == "config" and args.config_command == "set":
            interactive = is_interactive(no_input=args.no_input)
            return int(manage.cmd_set(args, stdout, interactive=interactive))
        if args.command == "config" and args.config_command == "new":
            return int(manage.cmd_new(args, stdout))
        if args.command == "config" and args.config_command == "delete":
            return int(manage.cmd_delete(args, stdout))
        if args.command == "config" and args.config_command == "backup":
            return int(manage.cmd_backup(args, stdout))
        if args.command == "config" and args.config_command == "restore":
            return int(manage.cmd_restore(args, stdout))
        config = load_config(args.config, warn=warn)
        LOG.set_log_level(config.settings.general.log_level)
        return int(COMMANDS[args.command](args, config, stdout, stderr))
    except (CliError, PresetError) as error:
        stderr.write(f"error: {error}\n")
        return int(ExitCode.FAILED)
    except KeyboardInterrupt:
        stderr.write("interrupted\n")
        return 130
