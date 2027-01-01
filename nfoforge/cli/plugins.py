"""`nfoforge plugins`: the plugins in the data folder and their repositories.

Runs without a profile. Nothing has loaded a plugin in this process, so a
change is made at once, unless a web UI is running on the same data folder: it
then waits for that one's next start.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
import getpass
import json
from pathlib import Path
import sys
from typing import TextIO

from nfoforge.cli.app import PROGRAM, CliError
from nfoforge.cli.console import is_interactive
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.config.paths import default_paths
from nfoforge.config.persistence import atomic_write_text
from nfoforge.plugins.index import IndexProblem
from nfoforge.plugins.index_writer import check_index, write_index
from nfoforge.plugins.install import PluginInstallError
from nfoforge.plugins.store import CatalogRow, PluginStore


def add_parser(commands: argparse._SubParsersAction) -> None:
    plugins = commands.add_parser(
        "plugins", help="Install, update and remove plugins, and their repositories."
    )
    actions = plugins.add_subparsers(
        dest="plugins_command", metavar="ACTION", required=True
    )
    actions.add_parser("list", help="The plugins in the data folder.")
    actions.add_parser("available", help="What the repositories have.")
    install = actions.add_parser(
        "install", help="Install a plugin from a repository, or from a ZIP file."
    )
    install.add_argument("plugin", metavar="ID|ZIP")
    install.add_argument(
        "--repo", metavar="URL", help="The repository, when several have the plugin."
    )
    update = actions.add_parser(
        "update", help="Update the plugins that came from a repository."
    )
    update.add_argument("plugin", metavar="ID", nargs="*", help="Default: all of them.")
    for name, text in (
        ("remove", "Remove a plugin. Its copy is kept in the plugins folder."),
        ("enable", "Load a plugin again."),
        ("disable", "Keep a plugin but do not load it."),
    ):
        actions.add_parser(name, help=text).add_argument("plugin", metavar="ID")
    for action in (install, update, actions.choices["remove"]):
        action.add_argument(
            "-y", "--yes", action="store_true", help="Do not ask whether to go on."
        )

    index = actions.add_parser(
        "index",
        help="For publishing plugins: write a repository's JSON file from a folder "
        "of plugin ZIPs.",
    )
    index.add_argument("folder", type=Path, metavar="FOLDER")
    index.add_argument("--name", required=True, help="What the repository is called.")
    index.add_argument(
        "--base-url",
        default="",
        metavar="URL",
        help="Where the ZIPs will be (default: beside the JSON file).",
    )
    index.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="FILE",
        help="Default: plugins.json in the folder.",
    )

    repo = actions.add_parser("repo", help="The repositories plugins come from.")
    repo_actions = repo.add_subparsers(
        dest="repo_command", metavar="ACTION", required=True
    )
    repo_actions.add_parser("list", help="The repositories that were added.")
    add = repo_actions.add_parser(
        "add",
        help="Add a repository. Its plugins run as NfoForge does: add only one "
        "whose maker you trust.",
    )
    add.add_argument("url", metavar="URL", help="The address of its JSON file.")
    add.add_argument(
        "--token",
        action="store_true",
        help="Ask for a token, for a private repository (read from standard "
        "input when nobody can be asked).",
    )
    repo_actions.add_parser(
        "remove", help="Remove a repository. Its plugins stay."
    ).add_argument("url", metavar="URL")


def cmd_plugins(args: argparse.Namespace, out: TextIO, err: TextIO) -> ExitCode:
    store = PluginStore(default_paths())
    try:
        if args.plugins_command == "repo":
            return _repositories(args, store, out)
        return _ACTIONS[args.plugins_command](args, store, out, err)
    except (IndexProblem, PluginInstallError) as error:
        raise CliError(str(error)) from None


def _table(rows: list[tuple[str, ...]], out: TextIO) -> None:
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    for row in rows:
        cells = (cell.ljust(width) for cell, width in zip(row, widths, strict=True))
        out.write("  ".join(cells).rstrip() + "\n")


def _agreed(args: argparse.Namespace, question: str, out: TextIO) -> bool:
    if args.yes:
        return True
    if not is_interactive(no_input=args.no_input):
        raise CliError("Nobody can be asked here; add --yes to go on")
    out.write(f"{question} [y/N] ")
    out.flush()
    return sys.stdin.readline().strip().lower() in ("y", "yes")


def _apply(store: PluginStore, out: TextIO, err: TextIO) -> ExitCode:
    """Make the prepared changes now, if nothing has the plugins loaded."""
    from nfoforge.server.instance import Instance

    instance = Instance(store.paths.state_root)
    if not instance.acquire():
        out.write("NfoForge is running; this happens when it is started again.\n")
        return ExitCode.OK
    try:
        problems = store.apply_changes()
    finally:
        instance.release()
    for problem in problems:
        err.write(f"error: {problem}\n")
    if problems:
        err.write("It is tried again when NfoForge is started.\n")
        return ExitCode.FAILED
    out.write("Done.\n")
    return ExitCode.OK


def _list(
    _args: argparse.Namespace, store: PluginStore, out: TextIO, _err: TextIO
) -> ExitCode:
    rows: list[tuple[str, ...]] = [("Plugin", "Version", "From", "State")]
    for row in store.installed():
        state = "on" if row.enabled else "off"
        if row.change:
            waits = "removed" if row.change.kind == "remove" else "installed"
            version = f" {row.change.version}" if row.change.version else ""
            state = f"{waits}{version if waits == 'installed' else ''} at next start"
        origin = "NfoForge" if row.shipped else row.source or "by hand"
        rows.append((row.plugin_id, row.version or "-", origin, row.problem or state))
    if len(rows) == 1:
        out.write("No plugins.\n")
    else:
        _table(rows, out)
    return ExitCode.OK


_STATES = {
    "new": "not installed",
    "current": "installed",
    "update": "update",
    "replace": "installed by hand",
    "elsewhere": "installed from elsewhere",
    "unfit": "does not fit",
}


def _catalog(store: PluginStore, err: TextIO) -> tuple[list[CatalogRow], set[str]]:
    """What the repositories have, and the addresses of those not read."""
    reads, rows = store.catalog(fresh=True)
    if not reads:
        raise CliError(f"No repository yet. Add one with: {PROGRAM} plugins repo add")
    for read in reads:
        if read.problem:
            err.write(f"warning: {read.repository.url}: {read.problem}\n")
        for left_out in read.index.problems if read.index else ():
            err.write(f"warning: {read.repository.name}: left out {left_out}\n")
    return rows, {read.repository.url for read in reads if read.problem}


def _available(
    _args: argparse.Namespace, store: PluginStore, out: TextIO, err: TextIO
) -> ExitCode:
    rows: list[tuple[str, ...]] = [("Plugin", "Version", "Repository", "State", "")]
    for row in _catalog(store, err)[0]:
        rows.append(
            (
                row.plugin.plugin_id,
                row.version.version if row.version else "-",
                row.repository_name,
                _STATES[row.state],
                row.newer if row.version is None else row.plugin.summary,
            )
        )
    _table(rows, out)
    return ExitCode.OK


def _install(
    args: argparse.Namespace, store: PluginStore, out: TextIO, err: TextIO
) -> ExitCode:
    archive = Path(args.plugin).expanduser()
    if archive.suffix.lower() == ".zip":
        details = store.inspect_zip(archive)
        named = f"{details.name} {details.version}".strip()
        over = "" if details.replaces is None else ", replacing the one installed"
        if not _agreed(args, f"Install {named} ({details.plugin_id}){over}?", out):
            return ExitCode.FAILED
        store.install_zip(archive, details.sha256)
        return _apply(store, out, err)
    found = [
        row
        for row in _catalog(store, err)[0]
        if row.plugin.plugin_id == args.plugin
        and (not args.repo or row.repository == args.repo)
    ]
    if not found:
        raise CliError(
            f"No repository has {args.plugin!r}. See: {PROGRAM} plugins available"
        )
    if len(found) > 1:
        raise CliError(
            "Several repositories have it; choose one with --repo: "
            + ", ".join(row.repository for row in found)
        )
    return _take(args, found, store, out, err)


def _take(
    args: argparse.Namespace,
    rows: list[CatalogRow],
    store: PluginStore,
    out: TextIO,
    err: TextIO,
) -> ExitCode:
    for row in rows:
        version = row.version.version if row.version else ""
        was = (
            f" (now {row.installed or 'unknown'})" if row.installed is not None else ""
        )
        out.write(f"{row.plugin.name} {version}{was}, from {row.repository}\n")
        if row.version and row.version.changes:
            for line in row.version.changes.splitlines():
                out.write(f"    {line}\n")
    if not _agreed(args, "Install?", out):
        return ExitCode.FAILED
    failed = False
    for row in rows:
        try:
            store.install_from_catalog(
                row.repository,
                row.plugin.plugin_id,
                row.version.version if row.version else "",
            )
        except (IndexProblem, PluginInstallError) as error:
            err.write(f"error: {row.plugin.plugin_id}: {error}\n")
            failed = True
    applied = _apply(store, out, err) if store.changes() else ExitCode.OK
    return ExitCode.FAILED if failed else applied


def _update(
    args: argparse.Namespace, store: PluginStore, out: TextIO, err: TextIO
) -> ExitCode:
    known = {row.plugin_id for row in store.installed()}
    if unknown := [name for name in args.plugin if name not in known]:
        raise CliError(f"Not installed: {', '.join(unknown)}")
    found, unread = _catalog(store, err)
    if args.plugin:
        sources = store.file.read().sources
        unread &= {sources[name].repository for name in args.plugin if name in sources}
    rows = [
        row
        for row in found
        if row.state == "update"
        and (not args.plugin or row.plugin.plugin_id in args.plugin)
    ]
    if rows:
        done = _take(args, rows, store, out, err)
    else:
        done = ExitCode.OK
        if not unread:
            out.write("Nothing to update.\n")
    if unread:
        err.write("error: Not every repository could be read; see above.\n")
        return ExitCode.FAILED
    return done


def _remove(
    args: argparse.Namespace, store: PluginStore, out: TextIO, err: TextIO
) -> ExitCode:
    if not _agreed(args, f"Remove {args.plugin}?", out):
        return ExitCode.FAILED
    store.remove(args.plugin)
    return _apply(store, out, err)


def _switch(
    args: argparse.Namespace, store: PluginStore, out: TextIO, _err: TextIO
) -> ExitCode:
    enabled = args.plugins_command == "enable"
    store.enable(args.plugin, enabled)
    out.write(f"{args.plugin} is {'on' if enabled else 'off'} from the next start.\n")
    return ExitCode.OK


def _index(
    args: argparse.Namespace, _store: PluginStore, out: TextIO, _err: TextIO
) -> ExitCode:
    index = write_index(args.folder, args.name, args.base_url)
    text = json.dumps(index, indent=2, ensure_ascii=False) + "\n"
    if problems := check_index(text.encode()):
        raise CliError("The index would not work: " + "; ".join(problems))
    target: Path = args.output or args.folder / "plugins.json"
    atomic_write_text(target, text)
    count = sum(len(plugin["versions"]) for plugin in index["plugins"])
    out.write(
        f"Wrote {target}: {len(index['plugins'])} plugin(s), {count} version(s), "
        f"{len(index.get('templates', []))} template(s).\n"
    )
    return ExitCode.OK


_ACTIONS: dict[
    str, Callable[[argparse.Namespace, PluginStore, TextIO, TextIO], ExitCode]
] = {
    "list": _list,
    "available": _available,
    "install": _install,
    "update": _update,
    "remove": _remove,
    "enable": _switch,
    "disable": _switch,
    "index": _index,
}


def _repositories(
    args: argparse.Namespace, store: PluginStore, out: TextIO
) -> ExitCode:
    if args.repo_command == "add":
        token = ""
        if args.token:
            token = (
                getpass.getpass("Token: ")
                if is_interactive(no_input=args.no_input)
                else sys.stdin.readline()
            ).strip()
        read = store.repositories.add(args.url, token)
        count = len(read.index.plugins) if read.index else 0
        out.write(f"Added {read.repository.name}: {count} plugin(s) for NfoForge.\n")
        return ExitCode.OK
    if args.repo_command == "remove":
        store.repositories.remove(args.url)
        out.write("Removed. Its plugins stay, without updates.\n")
        return ExitCode.OK
    repositories = store.file.read().repositories
    if not repositories:
        out.write("No repositories.\n")
    for repository in repositories:
        token = "  (with a token)" if repository.token else ""
        out.write(f"{repository.name}  {repository.url}{token}\n")
    return ExitCode.OK
