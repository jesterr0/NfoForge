"""`nfoforge serve`: the web UI.

FastAPI and uvicorn are the `server` extra, imported only here and only when
the command runs, so the rest of the command line works without them.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from typing import TYPE_CHECKING, Any, TextIO
import webbrowser

from nfoforge.backend.utils.working_dir import IS_FROZEN, PORTABLE_ROOT
from nfoforge.cli.app import CliError
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.config.paths import default_paths
from nfoforge.plugins.store import PluginStore

if TYPE_CHECKING:
    from nfoforge.server.instance import Instance
    from nfoforge.server.settings import ServerSettings

HOST_ENV_VAR = "NFOFORGE_HOST"
PORT_ENV_VAR = "NFOFORGE_PORT"
ALLOW_HOST_ENV_VAR = "NFOFORGE_ALLOW_HOST"
"""Comma-separated, added to `--allow-host`."""
ALLOW_ORIGIN_ENV_VAR = "NFOFORGE_ALLOW_ORIGIN"
"""Comma-separated, added to `--allow-origin`."""

SERVER_MISSING = (
    "The web UI needs the `server` extra, which is not installed. Install it "
    "with `uv sync --extra server` in the source checkout."
)

TRAY_MISSING = (
    "The tray icon needs the `tray` extra, which is not installed. Install it "
    "with `uv sync --extra server --extra tray` in the source checkout."
)

NETWORK_PREFERENCE = "tray-network-enabled"
"""An empty file in the data folder, there when the tray was told to let other
devices in."""

_WILDCARD_HOSTS = {"0.0.0.0": "127.0.0.1", "::": "::1"}  # noqa: S104 (mapped)


def add_parser(commands: argparse._SubParsersAction) -> None:
    serve = commands.add_parser(
        "serve",
        help="Serve the web UI (needs the `server` extra).",
        description="Serve the web UI. Without a login set, anyone who can reach "
        "the address can use NfoForge: keep it on this machine or your own "
        "network.",
    )
    serve.add_argument(
        "--host",
        metavar="ADDRESS",
        help=f"Listen on this address (default 127.0.0.1, or ${HOST_ENV_VAR}). "
        "0.0.0.0 listens on every address.",
    )
    serve.add_argument(
        "--port",
        type=int,
        metavar="PORT",
        help=f"Listen on this port (default 8766, or ${PORT_ENV_VAR}).",
    )
    serve.add_argument(
        "--allow-host",
        action="append",
        default=[],
        metavar="NAME",
        help="Also accept the page opened by this host name, e.g. "
        f"nas.local (repeatable; also ${ALLOW_HOST_ENV_VAR}). An IP address "
        "needs no entry.",
    )
    serve.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        metavar="ORIGIN",
        help="Also accept requests from this browser origin, e.g. "
        "https://nfoforge.example.com behind a proxy (repeatable; also "
        f"${ALLOW_ORIGIN_ENV_VAR}).",
    )
    serve.add_argument(
        "--open", action="store_true", help="Open the page in a browser."
    )
    serve.add_argument(
        "--tray",
        action="store_true",
        help="Run behind a tray icon, and open the page in a browser. Started "
        "again, it opens the page of the one already running.",
    )
    serve.add_argument(
        "--no-open", action="store_true", help="With --tray: do not open the page."
    )


def _port(args: argparse.Namespace) -> int:
    from nfoforge.server.settings import DEFAULT_PORT

    if args.port is not None:
        return args.port
    value = os.environ.get(PORT_ENV_VAR, "").strip()
    if not value:
        return DEFAULT_PORT
    try:
        return int(value)
    except ValueError:
        raise CliError(f"{PORT_ENV_VAR} must be a port number, not {value!r}") from None


def _listed(name: str) -> list[str]:
    """The comma-separated values of the variable `name`."""
    values = os.environ.get(name, "").split(",")
    return [value.strip() for value in values if value.strip()]


def _url(host: str, port: int) -> str:
    host = _WILDCARD_HOSTS.get(host, host)
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def _machine_names() -> list[str]:
    """This machine's own name, as another device would open the page by."""
    try:
        name = socket.gethostname().rstrip(".").encode("idna").decode("ascii").lower()
    except (OSError, UnicodeError):
        return []
    labels = name.split(".")
    label = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
    if len(name) > 253 or not all(label.fullmatch(part) for part in labels):
        return []
    return [labels[0], name] if len(labels) > 1 else [name]


def _open_running(instance: Instance, out: TextIO, *, open_page: bool) -> None:
    """For a second start: the page of the first, which may still be starting."""
    for _ in range(20):
        if url := instance.running_at():
            out.write(f"NfoForge is already running on {url}\n")
            if open_page:
                webbrowser.open(url)
            return
        time.sleep(0.5)
    raise CliError(
        "NfoForge is already running with this data folder, but its page does "
        "not answer yet. Open it from its tray icon."
    )


def _uvicorn(app: Any, settings: ServerSettings) -> Any:
    import uvicorn

    class Server(uvicorn.Server):
        async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
            # it waits for every open response, and a page's stream has no end
            app.state.stopping.set()
            await super().shutdown(sockets)

    return Server(
        uvicorn.Config(
            app,
            host=settings.host,
            port=settings.port,
            log_level="warning",
            log_config=None,
            timeout_graceful_shutdown=5,
        )
    )


def cmd_serve(args: argparse.Namespace, out: TextIO) -> ExitCode:
    try:
        import uvicorn  # noqa: F401

        from nfoforge.server.app import create_app
        from nfoforge.server.instance import Instance, find_free_port
        from nfoforge.server.settings import ServerSettings
    except ImportError as error:
        if (error.name or "").startswith("nfoforge"):
            raise  # a broken install, which the extra would not mend
        raise CliError(SERVER_MISSING) from None
    if args.tray:
        try:
            import pystray  # noqa: F401
        except ImportError:
            raise CliError(TRAY_MISSING) from None

    data_dir = default_paths().state_root
    host = args.host or os.environ.get(HOST_ENV_VAR, "").strip()
    network_preference: Path | None = None
    if not host and args.tray and sys.platform == "win32":
        network_preference = data_dir / NETWORK_PREFERENCE
        if network_preference.is_file():
            host = "0.0.0.0"  # noqa: S104 (turned on in the tray)
    settings = ServerSettings(
        data_dir=data_dir,
        host=host or "127.0.0.1",
        port=_port(args),
        allowed_hosts=[*_listed(ALLOW_HOST_ENV_VAR), *args.allow_host],
        allowed_origins=[*_listed(ALLOW_ORIGIN_ENV_VAR), *args.allow_origin],
    )

    instance = Instance(data_dir)
    if not instance.acquire():
        if args.tray:
            _open_running(instance, out, open_page=not args.no_open)
            return ExitCode.OK
        # only when it answers: some network folders cannot be locked at all
        if url := instance.running_at():
            raise CliError(f"NfoForge is already serving this data folder, on {url}")
    restarting = False
    try:
        # before anything loads a plugin
        problems = PluginStore(default_paths()).apply_changes()
        network_url = None
        if args.tray:
            settings.port = find_free_port(settings.host, settings.port)
            if not settings.is_loopback:
                names = _machine_names()
                settings.allowed_hosts.extend(names)
                named = names[:1] if settings.host in _WILDCARD_HOSTS else [host]
                network_url = _url(named[0], settings.port) if named else None
        try:
            app = create_app(settings)
        except ValueError as error:  # an allowed origin that is not an origin
            raise CliError(str(error)) from None
        url = _url(settings.host, settings.port)
        everywhere = (
            ", listening on every address" if settings.host in _WILDCARD_HOSTS else ""
        )
        out.write(f"NfoForge on {url}{everywhere} (Ctrl+C to stop)\n")
        out.flush()
        instance.serve_at(url)
        server = _uvicorn(app, settings)

        def restart() -> None:
            nonlocal restarting
            restarting = True
            server.should_exit = True

        app.state.plugin_problems = problems
        app.state.restart = restart
        if args.tray and PORTABLE_ROOT is not None:
            # its launcher, which starts the tray again, is what swaps the folders
            app.state.updates.root = PORTABLE_ROOT
            app.state.updates.restart = restart
            app.state.updates.tidy()
        try:
            if args.tray:
                from nfoforge.server.tray import run_tray

                run_tray(
                    app,
                    server,
                    url,
                    open_browser=not args.no_open,
                    network_preference=network_preference,
                    network_url=network_url,
                )
            else:
                if args.open:
                    import threading

                    threading.Timer(1.5, webbrowser.open, (url,)).start()
                server.run()
        except KeyboardInterrupt:
            # uvicorn re-raises SIGINT after its graceful shutdown
            pass
    finally:
        instance.release()
    return _start_again(args) if restarting else ExitCode.OK


def _start_again(args: argparse.Namespace) -> ExitCode:
    """Run the same command anew, without opening the page once more: it is
    open, and waits for this."""
    if IS_FROZEN:
        command = [sys.executable, *sys.argv[1:]]
    else:
        command = [sys.executable, *sys.orig_argv[1:]]
    if args.tray and "--no-open" not in command:
        command.append("--no-open")
    command = [part for part in command if part != "--open"]
    if sys.stdout is not None:  # there is none behind the tray icon on Windows
        sys.stdout.flush()
    if sys.platform != "win32":
        # the same process: what started it (systemd, Docker) still has it
        os.execv(command[0], command)  # noqa: S606
    if args.tray:
        from nfoforge.server.updates import update_ready

        if PORTABLE_ROOT is not None and update_ready(PORTABLE_ROOT):
            given = [
                part for part in sys.argv[1:] if part not in ("--open", "--no-open")
            ]
            command = [str(PORTABLE_ROOT / "NfoForge.exe"), *given, "--no-open"]
        subprocess.Popen(command)  # noqa: S603
        return ExitCode.OK
    # kept in this console, which would otherwise be taken back
    failed = subprocess.call(command)  # noqa: S603
    return ExitCode.FAILED if failed else ExitCode.OK
