"""A pretend Enc0re: its read API over HTTP, as far as NfoForge uses it."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Any
from urllib.parse import parse_qs, urlsplit

WRITES, READS = "pt_writes", "pt_reads"
EXPIRES = "2027-01-20T10:00:00Z"


class Enc0reSite:
    """`owner` has the release, if anybody; "ann" is whose tokens these are."""

    def __init__(self) -> None:
        self.owner = ""
        self.problem = ""
        self.unlisted = ""
        self.versions = ["1.0", "1.3"]
        self.asked: list[tuple[str, str]] = []
        self.checked: list[dict[str, str]] = []
        self.claimed: list[dict[str, Any]] = []
        self.broken = False
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self._answer("GET", {})

            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self._answer("POST", json.loads(raw or b"{}"))

            def _answer(self, method: str, body: dict[str, Any]) -> None:
                url = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(url.query).items()}
                scheme, _, token = (self.headers["Authorization"] or "").partition(" ")
                status, found = 401, {"detail": {"code": "invalid_token"}}
                if scheme == "Bearer" and token in (WRITES, READS):
                    status, found = site._reply(method, url.path, query, body, token)
                self.send_response(status)
                self.end_headers()
                text = "<html>" if site.broken else json.dumps(found)
                self.wfile.write(text.encode())

            def log_message(self, *_args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _reply(
        self, method: str, path: str, query: dict[str, str], body: Any, token: str
    ) -> tuple[int, Any]:
        path = path.removeprefix("/api/")
        self.asked.append((method, path))
        if method == "POST" and token == READS:
            return 403, {"detail": {"code": "write_scope_required", "message": "No."}}
        match method, path:
            case "GET", "version":
                return 200, {"contracts": {"read_api": self.versions}}
            case "GET", "v1/me":
                return 200, {"username": "ann", "group": {"name": "My Group"}}
            case "GET", "v1/releases/check":
                self.checked.append(query)
                return 200, self._check(query)
            case "POST", "v1/claims":
                if self.unlisted and not body["confirm_unlisted"]:
                    message = {"code": "unlisted_season", "message": self.unlisted}
                    return 409, {"detail": message}
                self.claimed.append(body)
                self.owner = "ann"
                return 201, {}
            case "POST", "v1/claims/4/renew":
                return 200, {}
            case "GET", "v1/claims":
                return 200, {"items": self._claims() if self.owner == "ann" else []}
            case "GET", "v1/requests":
                return 200, {"items": self._requests()}
        return 404, {"detail": {"code": "not_found", "message": "Nothing there."}}

    def _check(self, query: dict[str, str]) -> dict[str, Any]:
        found = {
            "media_type": query["media_type"],
            "tmdb_id": int(query["tmdb_id"]),
            "title": "The Movie",
            "problem": None,
            "problem_message": None,
            "season_number": None,
            "variant_key": None,
            "variant_label": None,
            "claim": None,
            "releases": 0,
            "blocked": None,
            "blocked_message": None,
            "needs_confirmation": False,
            "unlisted_message": self.unlisted or None,
        }
        if self.problem:
            return found | {"problem": "other", "problem_message": self.problem}
        found |= {"variant_key": "res=1080p", "variant_label": "1080p"}
        if self.owner:
            found |= {
                "claim": {
                    "id": 4,
                    "member": self.owner,
                    "mine": self.owner == "ann",
                    "created_at": "2026-12-20T10:00:00Z",
                    "expires_at": EXPIRES,
                },
                "blocked": "taken",
                "blocked_message": f"{self.owner} already claimed this.",
            }
        return found

    @staticmethod
    def _claims() -> list[dict[str, Any]]:
        work = {"season_number": None, "variant_label": "1080p", "media_type": "movie"}
        return [
            work | {"id": 9, "title": "For Ever", "tmdb_id": 2, "expires_at": None},
            work | {"id": 4, "title": "The Movie", "tmdb_id": 1, "expires_at": EXPIRES},
        ]

    @staticmethod
    def _requests() -> list[dict[str, Any]]:
        asked = {
            "source_label": "Tracker",
            "title": "Wanted Show",
            "season_number": 2,
            "variant_label": "2160p",
            "media_type": "tv",
            "tmdb_id": 3,
            "reward": {"amount": 125000.0, "unit": "BON"},
            "url": "https://tracker.example/requests/1",
            "claimed_by": None,
        }
        return [
            asked,
            asked | {"title": "Somebody's", "claimed_by": "bob"},
            asked
            | {
                "title": None,
                "name": "Unread Name",
                "media_type": None,
                "tmdb_id": None,
                "season_number": None,
                "variant_label": None,
                "reward": {"amount": None, "unit": None},
                "url": "javascript:alert(1)",
            },
        ]
