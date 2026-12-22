"""Webhook messages: what is sent, when, and what never leaves."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from nfoforge.server import notify
from nfoforge.server.notify import (
    Notice,
    NoticeKind,
    WebhookProblem,
    body_for,
    deliver,
)
from tests.test_server.test_server_drafts import (
    DRAFTS,
    NamedProcess,
    _create,
    _settled,
    client,
    movie,
    process,
    profile,
)
from tests.test_server.test_server_runs import _ended, _wait

__all__ = ["client", "movie", "process", "profile"]  # fixtures

HOOK = "https://hooks.example/secret-part"


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch, profile: Path) -> list[dict[str, Any]]:
    """What reached the webhook; nothing leaves the test."""
    found: list[dict[str, Any]] = []

    def post(url: str, body: dict[str, Any]) -> int:
        assert url == HOOK
        found.append(body)
        return 204

    monkeypatch.setattr(notify, "_post", post)
    text = profile.read_text("utf-8")
    assert 'webhook_url = ""' in text
    profile.write_text(
        text.replace('webhook_url = ""', f'webhook_url = "{HOOK}"'), "utf-8"
    )
    return found


def _events(sent: list[dict[str, Any]]) -> list[str]:
    return [body["event"] for body in sent]


def test_a_release_says_when_it_needs_somebody_and_how_it_ended(
    client: TestClient, process: NamedProcess, movie: Path, sent: list[dict[str, Any]]
) -> None:
    draft = _create(client, movie)
    assert _settled(client, draft)["state"] == "needs_input"
    _wait(lambda: _events(sent) == ["question"], 10)
    client.patch(f"{DRAFTS}/{draft}", json={"answers": {"search_result": "2"}})
    assert _settled(client, draft)["ready"]
    _wait(lambda: _events(sent) == ["question", "review"], 10)
    # a change made by whoever has it is not news
    client.patch(f"{DRAFTS}/{draft}", json={"release_notes": "x"})
    assert _settled(client, draft)["ready"]

    run = client.post(f"{DRAFTS}/{draft}/upload", json={}).json()
    _ended(client, run["id"])
    _wait(lambda: _events(sent) == ["question", "review", "uploaded"], 10)
    assert "Aither" in sent[-1]["text"]
    assert not any(str(movie.parent) in str(body) for body in sent)


def test_an_upload_that_fails_says_why(
    client: TestClient, process: NamedProcess, movie: Path, sent: list[dict[str, Any]]
) -> None:
    process.fails = True
    draft = _create(client, movie, tmdb_id="2")
    assert _settled(client, draft)["ready"]
    client.post(f"{DRAFTS}/{draft}/upload", json={})
    _wait(lambda: _events(sent) == ["review", "failed"], 10)
    assert "image host down" in sent[-1]["text"]


def test_a_discord_webhook_gets_a_message_that_pings_nobody() -> None:
    body = body_for(
        "https://discord.com/api/webhooks/1/abc",
        Notice(NoticeKind.UPLOADED, "@everyone", "x" * 5000),
    )
    assert body["allowed_mentions"] == {"parse": []}
    assert "@everyone" in body["content"] and len(body["content"]) <= 2000


def test_a_problem_never_names_the_address() -> None:
    notice = Notice(NoticeKind.TEST, "NfoForge")

    def broken(url: str, _body: dict[str, Any]) -> int:
        raise OSError(f"no route to {url}")

    for url, send in (
        (HOOK, broken),
        (HOOK, lambda *_a: 404),
        ("file:///secret-part", None),
    ):
        with pytest.raises(WebhookProblem) as problem:
            deliver(url, notice, send)
        assert "secret-part" not in str(problem.value)


def test_the_page_tests_the_saved_webhook_and_never_sees_it(
    client: TestClient, sent: list[dict[str, Any]]
) -> None:
    test = "/api/profiles/config/webhook/test"
    assert client.post(test).json() == {"sent": True}
    assert _events(sent) == ["test"]
    form = client.get("/api/profiles/config/settings")
    assert "secret-part" not in form.text
    saved = client.put(
        "/api/profiles/config/settings",
        json={
            "version": form.json()["version"],
            "changes": {"general.webhook_url": ""},
        },
    )
    assert saved.status_code == 200, saved.text
    assert client.post(test).status_code == 409
