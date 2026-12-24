"""Messages sent to a webhook when a release needs somebody, or went out.

One address per profile (`general.webhook_url`): a Discord webhook gets a
Discord message, any other address a JSON object. Off while it is blank. What
is sent names the release and its trackers, never a path or a credential, and
the address itself is a credential: it is never logged.

Sending happens on a thread of its own and is tried once. A webhook that does
not answer is a line in the log and nothing more.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from enum import StrEnum
import queue
import threading
from typing import Any
from urllib.parse import urlsplit

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.config.config import ConfigManager
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.utils.secret_redaction import scrub_secrets

_TIMEOUT_SECONDS = 10
_DISCORD_HOSTS = frozenset(
    {"discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com"}
)
_DISCORD_LONGEST = 2000
_LONGEST_TEXT = 500


class NoticeKind(StrEnum):
    REVIEW = "review"
    """A release is worked out and waits to be looked at."""
    QUESTION = "question"
    """It cannot go on without an answer, or something in it is wrong."""
    UPLOADED = "uploaded"
    MADE = "made"
    """Its files are made, for trackers that have uploads off."""
    FAILED = "failed"
    TEST = "test"


_WORDS: Mapping[NoticeKind, str] = {
    NoticeKind.REVIEW: "Ready for review",
    NoticeKind.QUESTION: "Needs you",
    NoticeKind.UPLOADED: "Uploaded",
    NoticeKind.MADE: "Files made, not uploaded",
    NoticeKind.FAILED: "Not uploaded",
    NoticeKind.TEST: "Test message",
}


@dataclass(frozen=True, slots=True)
class Notice:
    event: NoticeKind
    release: str
    text: str = ""
    profile: str = ""


class WebhookProblem(Exception):
    """The message did not arrive; says why, without the address."""


type Send = Callable[[str, dict[str, Any]], int]


def _post(url: str, body: dict[str, Any]) -> int:
    with new_http_session() as session:
        response = session.post(
            url, json=body, timeout=_TIMEOUT_SECONDS, allow_redirects=False
        )
        return response.status_code or 0


def body_for(url: str, notice: Notice) -> dict[str, Any]:
    heading = f"{_WORDS[notice.event]}: {notice.release}"
    text = scrub_secrets(notice.text)
    if len(text) > _LONGEST_TEXT:
        text = f"{text[: _LONGEST_TEXT - 1]}…"
    parts = urlsplit(url)
    if parts.hostname in _DISCORD_HOSTS and parts.path.startswith("/api/"):
        content = f"**{heading}**" + (f"\n{text}" if text else "")
        return {
            "username": "NfoForge",
            "content": content[:_DISCORD_LONGEST],
            # a release's name must not be able to ping a server
            "allowed_mentions": {"parse": []},
        }
    return {
        **asdict(notice),
        "event": str(notice.event),
        "text": text,
        "title": heading,
    }


def deliver(url: str, notice: Notice, send: Send | None = None) -> None:
    """Send `notice` now. Raises `WebhookProblem` when it is not taken."""
    if urlsplit(url).scheme not in {"http", "https"}:
        raise WebhookProblem("The address must start with https:// or http://")
    try:
        status = (send or _post)(url, body_for(url, notice))
    except Exception as error:
        # its text may hold the address, which is a credential
        raise WebhookProblem(
            f"The webhook could not be reached ({type(error).__name__})"
        ) from None
    if not 200 <= status < 300:
        raise WebhookProblem(f"The webhook answered with HTTP {status}")


class Notifier:
    def __init__(self, send: Send | None = None) -> None:
        self._send = send
        self._queue: queue.SimpleQueue[tuple[str, Notice]] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def tell(
        self, config: ConfigManager, event: NoticeKind, release: str, text: str = ""
    ) -> None:
        """Send a message when the profile has a webhook. Never raises for one
        that does not work, and never waits for it."""
        url = config.settings.general.webhook_url
        if not url:
            return
        notice = Notice(event, release, text, config.program.current_config or "")
        self._queue.put((url, notice))
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._work, name="nfoforge-web-notify", daemon=True
                )
                self._thread.start()

    def _work(self) -> None:
        while True:
            url, notice = self._queue.get()
            try:
                deliver(url, notice, self._send)
            except WebhookProblem as error:
                LOG.warning(LOG.LOG_SOURCE.BE, f"Webhook ({notice.event}): {error}")
            except Exception as error:  # the next one may go better
                LOG.error(LOG.LOG_SOURCE.BE, f"Webhook: {type(error).__name__}")
