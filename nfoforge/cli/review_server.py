"""Showing the screenshot review page from a terminal.

On a desktop the page just opens in the browser. On a server reached over SSH
there is no browser to open, so the page's folder is served instead: read-only,
on this machine's loopback address only, and only while the question is open.
The person reaches it through an SSH tunnel, the way Jupyter or TensorBoard on
a remote machine are reached, so the release's images are never on the open
network.

Picks are still typed at the terminal; the page only shows the images.
"""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sys
import threading
from typing import Any
import webbrowser

DEFAULT_PORT = 8765
"""The port tried first. A fixed one lets a `LocalForward` in `~/.ssh/config`
be set up once."""
LOOPBACK = "127.0.0.1"
HOST_ENV_VAR = "NFOFORGE_REVIEW_HOST"
"""The address to serve on in place of loopback. A container sets it to
`0.0.0.0`: its loopback is its own, so a published port reaches nothing
bound there. The container's port mapping is then what limits who can see it."""


def bind_host() -> str:
    return os.environ.get(HOST_ENV_VAR, "").strip() or LOOPBACK


def over_ssh() -> bool:
    return bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"))


def can_open_browser() -> bool:
    """Whether a browser would open on the screen this terminal is on.

    Not over SSH, and not on a Unix without a display, where `webbrowser`
    would start a text browser inside this very terminal.
    """
    if over_ssh():
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def tunnel_command(port: int) -> str:
    """The command that reaches `port` here from the person's own computer."""
    host = "SERVER"
    parts = os.environ.get("SSH_CONNECTION", "").split()
    if len(parts) >= 3:
        host = parts[2]
    user = os.environ.get("USER") or os.environ.get("USERNAME")
    target = f"{user}@{host}" if user else host
    return f"ssh -L {port}:localhost:{port} {target}"


class _Handler(SimpleHTTPRequestHandler):
    """The folder's files, and nothing else: no listings, no log lines."""

    def list_directory(self, path: Any) -> None:
        self.send_error(404)

    def log_message(self, format: str, *args: Any) -> None:
        # the terminal is the run's screen; nothing may be written to it
        return


class ReviewServer:
    """Serves the folder of one review page while it is needed."""

    def __init__(self, page: Path, port: int = DEFAULT_PORT) -> None:
        self.page = page
        self.port = port
        self._server: ThreadingHTTPServer | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def url(self) -> str:
        port = self._server.server_address[1] if self._server else self.port
        return f"http://localhost:{port}/{self.page.name}"

    @property
    def bound_port(self) -> int:
        return int(self._server.server_address[1]) if self._server else self.port

    def start(self) -> None:
        """Serve the page's folder; another free port if the usual one is taken."""
        if self._server is not None:
            return
        handler = partial(_Handler, directory=str(self.page.parent))
        host = bind_host()
        try:
            server = ThreadingHTTPServer((host, self.port), handler)
        except OSError:
            if host != LOOPBACK:
                # a container publishes this one port; any other is unreachable
                raise
            server = ThreadingHTTPServer((host, 0), handler)
        server.daemon_threads = True
        threading.Thread(
            target=server.serve_forever, name="nfoforge-review", daemon=True
        ).start()
        self._server = server

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def show_review_page(server: ReviewServer) -> list[str]:
    """Open the page, or serve it; returns what to tell the person."""
    page = server.page
    if not server.running and can_open_browser():
        try:
            if webbrowser.open(page.as_uri()):
                return [f"Opened {page}"]
        except (OSError, ValueError, webbrowser.Error):
            pass
    try:
        server.start()
    except OSError as error:
        return [f"Could not serve the page ({error}); open {page} in a browser"]
    lines = [f"Review page: {server.url}"]
    if bind_host() != LOOPBACK:
        lines.append(
            "(served on every address: from another computer, put this "
            "machine's address in place of localhost)"
        )
    elif over_ssh():
        port = server.bound_port
        lines += [
            f"From your own computer, first run: {tunnel_command(port)}",
            f"(or add `LocalForward {port} localhost:{port}` to its ~/.ssh/config "
            "once)",
        ]
    lines.append("It is served until this question is answered.")
    return lines
