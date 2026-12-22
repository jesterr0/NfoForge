"""`nfoforge serve`: the web UI.

FastAPI and uvicorn are the `server` extra, imported only here and only when
the command runs, so the rest of the command line works without them.
"""

from __future__ import annotations

import argparse
import os
from typing import TextIO

from nfoforge.cli.app import CliError
from nfoforge.cli.exit_codes import ExitCode
from nfoforge.config.paths import default_paths

HOST_ENV_VAR = "NFOFORGE_HOST"
PORT_ENV_VAR = "NFOFORGE_PORT"
ALLOW_HOST_ENV_VAR = "NFOFORGE_ALLOW_HOST"
"""Comma-separated, added to `--allow-host`."""

SERVER_MISSING = (
    "The web UI needs the `server` extra, which is not installed. Install it "
    "with `uv sync --extra server` in the source checkout."
)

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
        "https://nfoforge.example.com behind a proxy (repeatable).",
    )
    serve.add_argument(
        "--open", action="store_true", help="Open the page in a browser."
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


def _url(host: str, port: int) -> str:
    host = _WILDCARD_HOSTS.get(host, host)
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def cmd_serve(args: argparse.Namespace, out: TextIO) -> ExitCode:
    try:
        import uvicorn

        from nfoforge.server.app import WILDCARD_HOSTS, create_app
        from nfoforge.server.settings import ServerSettings
    except ImportError:
        raise CliError(SERVER_MISSING) from None

    env_hosts = os.environ.get(ALLOW_HOST_ENV_VAR, "")
    settings = ServerSettings(
        data_dir=default_paths().state_root,
        host=args.host or os.environ.get(HOST_ENV_VAR, "").strip() or "127.0.0.1",
        port=_port(args),
        allowed_hosts=[
            *(h.strip() for h in env_hosts.split(",") if h.strip()),
            *args.allow_host,
        ],
        allowed_origins=list(args.allow_origin),
    )
    try:
        app = create_app(settings)
    except ValueError as error:  # an --allow-origin that is not an origin
        raise CliError(str(error)) from None
    url = _url(settings.host, settings.port)
    everywhere = (
        ", listening on every address" if settings.host in WILDCARD_HOSTS else ""
    )
    out.write(f"NfoForge on {url}{everywhere} (Ctrl+C to stop)\n")
    out.flush()
    if args.open:
        import threading
        import webbrowser

        threading.Timer(1.5, webbrowser.open, (url,)).start()
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=settings.host,
            port=settings.port,
            log_level="warning",
            log_config=None,
            timeout_graceful_shutdown=5,
        )
    )
    try:
        server.run()
    except KeyboardInterrupt:
        # uvicorn re-raises SIGINT after its graceful shutdown
        pass
    return ExitCode.OK
