"""Showing the screenshot review page from a terminal, local or over SSH."""

from __future__ import annotations

import io
from pathlib import Path
import socket
import urllib.error
import urllib.request

import pytest

from nfoforge.cli import review_server
from nfoforge.cli.console import TerminalPrompter
from nfoforge.cli.review_server import ReviewServer, show_review_page


@pytest.fixture
def page(tmp_path: Path) -> Path:
    page = tmp_path / "review.html"
    page.write_text("<p>review</p>", encoding="utf-8")
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "01.png").write_bytes(b"png")
    return page


@pytest.fixture
def over_ssh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSH_CONNECTION", "10.0.0.2 51000 10.0.0.9 22")
    monkeypatch.setenv("USER", "me")


def _get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_serves_the_page_and_its_images_only(page: Path) -> None:
    server = ReviewServer(page, _free_port())
    server.start()
    try:
        assert _get(server.url) == (200, b"<p>review</p>")
        base = server.url.rsplit("/", 1)[0]
        assert _get(f"{base}/img/01.png") == (200, b"png")
        assert _get(f"{base}/img/")[0] == 404  # no listings
        assert server._server is not None
        assert server._server.server_address[0] == "127.0.0.1"
    finally:
        server.stop()
    assert not server.running


def test_a_taken_port_falls_back_to_a_free_one(page: Path) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        server = ReviewServer(page, port)
        server.start()
        try:
            assert server.bound_port != port
            assert _get(server.url)[0] == 200
        finally:
            server.stop()


@pytest.mark.usefixtures("over_ssh")
def test_over_ssh_it_serves_and_names_the_tunnel(page: Path) -> None:
    server = ReviewServer(page, _free_port())
    try:
        lines = show_review_page(server)
    finally:
        server.stop()

    port = server.port
    assert lines[0] == f"Review page: http://localhost:{port}/review.html"
    assert f"ssh -L {port}:localhost:{port} me@10.0.0.9" in lines[1]
    assert f"LocalForward {port} localhost:{port}" in lines[2]


def test_on_a_desktop_it_opens_the_browser(
    page: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(review_server, "can_open_browser", lambda: True)
    monkeypatch.setattr(
        review_server.webbrowser, "open", lambda url: opened.append(url) or True
    )
    server = ReviewServer(page, _free_port())

    lines = show_review_page(server)

    assert opened == [page.as_uri()]
    assert lines == [f"Opened {page}"]
    assert not server.running


@pytest.mark.usefixtures("over_ssh")
def test_the_line_prompter_serves_the_page_until_answered(page: Path) -> None:
    port = _free_port()
    out = io.StringIO()
    prompter = TerminalPrompter(io.StringIO("o\n2\n"), out, review_port=port)
    from nfoforge.core.workflow.decisions import Decision, DecisionKind

    decision = Decision(
        DecisionKind.SCREENSHOT_PICK,
        "Pick",
        context={"review_page": str(page), "candidates": 3},
    )

    assert prompter(decision) == "2"
    assert f"http://localhost:{port}/review.html" in out.getvalue()
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2)


EVERY_ADDRESS = "0.0.0.0"  # noqa: S104 -- what a container serves on


def test_review_host_variable_binds_that_address(
    page: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A container serves on every address, so its published port reaches it."""
    monkeypatch.setenv(review_server.HOST_ENV_VAR, EVERY_ADDRESS)
    monkeypatch.setattr(review_server, "can_open_browser", lambda: False)
    server = ReviewServer(page, port=0)
    try:
        lines = show_review_page(server)
        assert server._server is not None
        assert server._server.server_address[0] == EVERY_ADDRESS
        assert any("in place of localhost" in line for line in lines)
        status, body = _get(server.url)
        assert (status, body) == (200, b"<p>review</p>")
    finally:
        server.stop()


def test_review_host_variable_does_not_fall_back_to_another_port(
    page: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the published port is reachable, so a taken one is an error."""
    monkeypatch.setenv(review_server.HOST_ENV_VAR, EVERY_ADDRESS)
    with socket.socket() as taken:
        taken.bind((EVERY_ADDRESS, 0))
        taken.listen()
        server = ReviewServer(page, port=taken.getsockname()[1])
        with pytest.raises(OSError):
            server.start()
        assert not server.running
