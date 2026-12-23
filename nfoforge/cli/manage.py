"""Looking after what NfoForge keeps, from the terminal: one setting at a time
(`config get`, `config set`), a backup of the profiles (`config backup`,
`config restore`), saved jobs (`jobs delete`) and the working folder (`clear`).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable
import getpass
import json
from pathlib import Path
import sys
from typing import Any, TextIO

from nfoforge.backend.jobs import JobListing, delete_job
from nfoforge.backend.jobs.store import JobStoreError
from nfoforge.cli.app import (
    PROGRAM,
    CliError,
    choose_profile,
    require_data_folder_ready,
)
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.config.transfer import (
    NameConflict,
    TransferError,
    apply_import,
    available_profiles,
    export_bundle,
    plan_import,
    read_bundle,
    render_export_summary,
    render_import_summary,
)
from nfoforge.core.profile_files import (
    ProfileFileError,
    create_profile,
    delete_profile,
)
from nfoforge.core.profile_settings import (
    Field,
    SettingsError,
    SettingsForm,
    read_form,
    save_changes,
)
from nfoforge.core.storage import DEFAULT_DAYS, StorageError, clear, usage
from nfoforge.enums.automation import JobState
from nfoforge.server.instance import Instance

_YES = {"true", "yes", "on", "1"}
_NO = {"false", "no", "off", "0"}


# --------------------------------------------------------------------------
# arguments
# --------------------------------------------------------------------------
def add_config_parsers(actions: argparse._SubParsersAction) -> None:
    get = actions.add_parser(
        "get", help="Show a setting, or every one under a name (all without one)."
    )
    get.add_argument(
        "setting", nargs="?", default="", help="E.g. general.timeout or tracker.aither."
    )
    change = actions.add_parser(
        "set", help="Change one setting. The profile's old file is kept."
    )
    change.add_argument("setting", help="E.g. general.timeout.")
    change.add_argument(
        "value",
        nargs="?",
        help="The new value. Leave it out for a credential: it is asked for, or "
        "read from standard input, and so stays out of the shell's history.",
    )
    new = actions.add_parser("new", help="Make another profile.")
    new.add_argument("name", metavar="NAME")
    new.add_argument(
        "--from",
        dest="copy_of",
        metavar="PROFILE",
        help="Copy this one, with its credentials, instead of starting empty.",
    )
    gone = actions.add_parser(
        "delete", help="Delete a profile. Its file is kept in old_configs."
    )
    gone.add_argument("name", metavar="NAME")
    backup = actions.add_parser(
        "backup", help="Save every profile and NFO template to a ZIP."
    )
    backup.add_argument("file", type=Path, metavar="FILE")
    backup.add_argument(
        "--with-credentials",
        action="store_true",
        help="Keep the keys and passwords in it, and the plugins' settings. "
        "Whoever has the file then has your tracker accounts.",
    )
    restore = actions.add_parser(
        "restore", help="Bring profiles and templates back from a backup."
    )
    restore.add_argument("file", type=Path, metavar="FILE")
    restore.add_argument(
        "--conflict",
        choices=[policy.name.lower().replace("_", "-") for policy in NameConflict],
        default="keep-both",
        help="What to do with a name that is taken (default: keep-both). What is "
        "replaced is kept in old_configs.",
    )


def add_job_parser(actions: argparse._SubParsersAction) -> None:
    delete = actions.add_parser(
        "delete", help="Delete saved jobs. Never the release's own files."
    )
    delete.add_argument("job", nargs="+", metavar="JOB")
    delete.add_argument("--yes", action="store_true", help="Do not ask first.")


def add_clear_parser(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser(
        "clear",
        help="Show what old screenshots, torrents and NFOs take up, and delete "
        "them with --apply.",
    )
    parser.add_argument(
        "--older-than",
        type=int,
        default=DEFAULT_DAYS,
        metavar="DAYS",
        help=f"Only what has not changed for this long (default {DEFAULT_DAYS}).",
    )
    parser.add_argument(
        "--finished",
        action="store_true",
        help="Finished releases too. They can then not be sent to more trackers.",
    )
    parser.add_argument("--apply", action="store_true", help="Delete it.")


# --------------------------------------------------------------------------
# settings
# --------------------------------------------------------------------------
def _form(args: argparse.Namespace) -> tuple[str, Path, SettingsForm]:
    require_data_folder_ready()
    profile = choose_profile(args.config)
    path = default_paths().user_configs / f"{profile}.toml"
    try:
        return profile, path, read_form(profile, path)
    except SettingsError as error:
        raise CliError(str(error)) from None


def shown(found: Field) -> str:
    """A setting's value as `config set` takes it. Never a credential."""
    if found.kind == "secret":
        return "(set)" if found.set else "(not set)"
    if found.kind == "bool":
        return "true" if found.value else "false"
    if found.kind == "choice" and not str(found.value or "").strip():
        # a line ending is a choice too, and only its label can be seen
        labels = (c["label"] for c in found.choices or () if c["value"] == found.value)
        return next(labels, "")
    if isinstance(found.value, (list, dict)):
        return json.dumps(found.value, ensure_ascii=False)
    return "" if found.value is None else str(found.value)


def typed(found: Field, text: str) -> Any:
    """`text` as the kind of value the setting has. What is wrong with a value of
    the right kind is `save_changes`' to say."""
    word = text.strip()
    if found.kind == "bool":
        if word.lower() in _YES | _NO:
            return word.lower() in _YES
        raise CliError(f"{found.path} is true or false, not {text!r}")
    if found.kind in ("integer", "float"):
        try:
            return int(word) if found.kind == "integer" else float(word)
        except ValueError:
            raise CliError(f"{found.path} is a number, not {text!r}") from None
    if found.kind == "choice":
        for choice in found.choices or ():
            if word.casefold() in (
                choice["value"].casefold(),
                choice["label"].casefold(),
            ):
                return choice["value"]
        return word
    if found.kind == "words" and not word.startswith("["):
        return [item.strip() for item in word.split(",") if item.strip()]
    if found.kind in ("order", "words", "rules", "tokens", "sites"):
        try:
            return json.loads(word)
        except ValueError as error:
            raise CliError(
                f"{found.path} takes JSON, as config get shows it: {error}"
            ) from None
    return text


def cmd_get(args: argparse.Namespace, out: TextIO) -> ExitCode:
    fields = _form(args)[2].fields()
    name = args.setting.strip().rstrip(".")
    if name in fields:
        out.write(f"{shown(fields[name])}\n")
        return ExitCode.OK
    under = [f for path, f in fields.items() if not name or path.startswith(f"{name}.")]
    if not under:
        raise _no_setting(name, fields)
    for found in under:
        out.write(f"{found.path} = {shown(found)}\n")
    return ExitCode.OK


def _no_setting(name: str, fields: Iterable[str]) -> CliError:
    last = name.rpartition(".")[2].lower()
    near = [path for path in fields if last and last in path.lower()][:5]
    hint = (
        f" Did you mean: {', '.join(near)}?"
        if near
        else f" List them with: {PROGRAM} config get"
    )
    return CliError(f"There is no setting {name!r}.{hint}")


def cmd_set(args: argparse.Namespace, out: TextIO, *, interactive: bool) -> ExitCode:
    profile, path, form = _form(args)
    fields = form.fields()
    found = fields.get(args.setting)
    if found is None:
        raise _no_setting(args.setting, fields)
    text = args.value
    if text is None and interactive:
        ask = getpass.getpass if found.kind == "secret" else input
        text = ask(f"{found.path}: ")
    elif text is None:
        text = sys.stdin.readline().rstrip("\r\n")
        if not text:
            raise CliError("Give the value, or send it on standard input")
    try:
        saved = save_changes(
            profile, path, form.version, {found.path: typed(found, text)}
        )
    except SettingsError as error:
        raise CliError(str(error)) from None
    if not saved.changed:
        out.write("It has that value already.\n")
        return ExitCode.OK
    out.write(f"{found.path} = {shown(saved.form.fields()[found.path])}\n")
    out.write(f"The old profile is kept at {saved.backup}\n")
    return ExitCode.OK


def cmd_new(args: argparse.Namespace, out: TextIO) -> ExitCode:
    require_data_folder_ready()
    try:
        name = create_profile(args.name, args.copy_of)
    except ProfileFileError as error:
        raise CliError(str(error)) from None
    out.write(f"Made {default_paths().user_configs / f'{name}.toml'}\n")
    if args.copy_of:
        out.write(
            "It does not watch a folder for new releases, even if that one does.\n"
        )
    return ExitCode.OK


def cmd_delete(args: argparse.Namespace, out: TextIO) -> ExitCode:
    require_data_folder_ready()
    if web_ui_running():
        raise CliError(
            "The web UI is running and may be using it. Delete it there, under "
            "Settings > Profiles."
        )
    try:
        kept = delete_profile(args.name)
    except ProfileFileError as error:
        raise CliError(str(error)) from None
    out.write(f"Deleted {args.name}. Its file is kept at {kept}\n")
    return ExitCode.OK


# --------------------------------------------------------------------------
# backup
# --------------------------------------------------------------------------
def cmd_backup(args: argparse.Namespace, out: TextIO) -> ExitCode:
    require_data_folder_ready()
    paths = default_paths()
    target: Path = args.file.expanduser()
    if target.exists() or target.with_name(f"{target.name}.zip").exists():
        raise CliError(f"{target} is there already; give another name")
    try:
        outcome = export_bundle(
            paths,
            available_profiles(paths),
            target,
            args.with_credentials,
            everything=True,
        )
    except TransferError as error:
        raise CliError(str(error)) from None
    out.write(f"{render_export_summary(outcome)}\n")
    return ExitCode.OK


def cmd_restore(args: argparse.Namespace, out: TextIO) -> ExitCode:
    require_data_folder_ready()
    paths = default_paths()
    policy = NameConflict[args.conflict.replace("-", "_").upper()]
    try:
        contents = read_bundle(args.file.expanduser())
        plan = plan_import(paths, contents, policy)
        outcome = apply_import(paths, contents, plan, ConfigManager.validator())
    except TransferError as error:
        raise CliError(str(error)) from None
    out.write(f"{render_import_summary(outcome)}\n")
    return ExitCode.OK


# --------------------------------------------------------------------------
# saved jobs and the working folder
# --------------------------------------------------------------------------
def web_ui_running() -> bool:
    """Whether a web UI has the data folder, and so may have a draft open."""
    instance = Instance(default_paths().state_root)
    if not instance.acquire():
        return True
    instance.release()
    return False


def delete_jobs(
    jobs: list[JobListing],
    out: TextIO,
    *,
    yes: bool,
    ask: Callable[[str], str] | None,
) -> ExitCode:
    """Delete `jobs`, once each, after asking. `ask` is None with nobody there."""
    jobs = list({job.path: job for job in jobs}.values())
    busy = [job for job in jobs if job.state in (JobState.DRAFT, JobState.RUNNING)]
    if busy and web_ui_running():
        raise CliError(
            f"The web UI is running and may be working on {busy[0].path.name}. "
            "Delete it on its Releases page."
        )
    for job in jobs:
        out.write(f"{job.path.name}  {job.state:<17}  {job.name}\n")
    if not yes:
        if ask is None:
            raise CliError("Nothing deleted. Add --yes to delete without being asked")
        if ask(
            f"Delete {len(jobs)} saved job(s)? [y/N] "
        ).strip().lower() not in _YES | {"y"}:
            out.write("Nothing deleted.\n")
            return ExitCode.OK
    try:
        for job in jobs:
            delete_job(job.path)
    except JobStoreError as error:
        raise CliError(str(error)) from None
    out.write(f"Deleted {len(jobs)}.\n")
    return ExitCode.OK


def size_text(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{value:.0f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def cmd_clear(
    args: argparse.Namespace, config: ConfigManager, out: TextIO, err: TextIO
) -> ExitCode:
    days = args.older_than
    if days < 1:
        raise CliError("--older-than takes 1 day or more")
    try:
        found = usage(config, days)
        old, done = found.old_generated, found.old_finished
        out.write(f"Working folder: {found.folder}\n")
        for label, every, part in (
            ("Generated files", found.generated, old),
            ("Finished releases", found.finished, done),
        ):
            out.write(
                f"{label + ':':<18} {size_text(every.size)} in {len(every.items)}; "
                f"{size_text(part.size)} in {len(part.items)} older than {days} days\n"
            )
        if found.in_use:
            out.write(f"Kept, for releases not finished: {found.in_use}\n")
        if not args.apply:
            out.write("Nothing deleted. Add --apply to delete what is old")
            out.write(".\n" if args.finished else " (--finished for releases too).\n")
            return ExitCode.OK
        cleared = clear(config, days, finished=args.finished)
    except StorageError as error:
        raise CliError(str(error)) from None
    out.write(f"Deleted {cleared.items}, {size_text(cleared.size)}.\n")
    for problem in cleared.problems:
        err.write(f"warning: not deleted: {problem}\n")
    return ExitCode.PARTIAL if cleared.problems else ExitCode.OK
