"""Enc0re, the site where a group's members claim what they work on: who has
claimed a release, and the member's own claims and the open requests. It reads
a release name by the group's own rules, so nothing of those is known here."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any
from urllib.parse import quote

import niquests

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.enums.media_type import MediaType
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.plugins.index import IndexProblem, check_url
from nfoforge.utils.secret_redaction import scrub_secrets

READS_NAMES = "1.3"
"""The read API that says what a release name is."""


class Enc0reError(RuntimeError):
    """The site did not do as asked; the message says why."""


@dataclass(frozen=True, slots=True)
class Claim:
    claim_id: int
    member: str
    mine: bool
    expires: str = ""


@dataclass(frozen=True, slots=True)
class Standing:
    """What a release is to the group, and who has claimed it."""

    title: str
    variant: str = ""
    season: int | None = None
    claim: Claim | None = None
    problem: str = ""
    """Why it is nothing the group claims, such as another group's release."""
    blocked: str = ""
    """Why it cannot be claimed, when nobody has it."""
    warnings: tuple[str, ...] = ()
    """What there is to know before it is claimed."""
    work: Mapping[str, Any] | None = None
    """What claiming it sends."""

    @property
    def taken(self) -> bool:
        return self.claim is not None and not self.claim.mine

    @property
    def free(self) -> bool:
        return self.work is not None and self.claim is None and not self.blocked

    @property
    def name(self) -> str:
        season = "" if self.season is None else f"Season {self.season}"
        return " · ".join(part for part in (self.title, season, self.variant) if part)


@dataclass(frozen=True, slots=True)
class Enc0re:
    """One site, with a member's token for it."""

    name: str
    url: str
    token: str
    claims_uploads: bool = False
    """Claim what is uploaded, or renew the claim on it."""
    site_id: str = ""

    def test(self, timeout: int) -> str:
        """Who the token is, e.g. `ann of My Group`."""
        me = self._ask("GET", "me", timeout)
        group = me.get("group") if isinstance(me, dict) else None
        if not isinstance(group, dict) or not me.get("username"):
            raise Enc0reError("That is not an Enc0re site")
        versions = self._ask("GET", "/api/version", timeout)
        contracts = versions.get("contracts") if isinstance(versions, dict) else None
        if READS_NAMES not in ((contracts or {}).get("read_api") or ()):
            raise Enc0reError("The site's Enc0re is too old: it takes 0.5.0 or newer")
        return f"{me['username']} of {group.get('name') or self.name}"

    def standing(
        self, release: str, media_type: MediaType, tmdb_id: str, timeout: int
    ) -> Standing:
        """What a release of this name is to the group."""
        found = self._ask(
            "GET",
            "releases/check",
            timeout,
            params={
                "name": release[:512],
                "media_type": "tv" if media_type is MediaType.SERIES else "movie",
                "tmdb_id": tmdb_id,
            },
        )
        try:
            return _standing(found)
        except (KeyError, TypeError, AttributeError):
            raise Enc0reError(f"{self.name} gave an answer it should not") from None

    def claim(self, standing: Standing, timeout: int, *, sure: bool = False) -> None:
        """Claim it for the member; `sure` goes past the standing's warnings."""
        work = {**(standing.work or {}), "confirm": sure, "confirm_unlisted": sure}
        self._ask("POST", "claims", timeout, json=work)

    def renew(self, claim_id: int, timeout: int) -> None:
        self._ask("POST", f"claims/{claim_id}/renew", timeout)

    def claims(self, timeout: int) -> list[dict[str, Any]]:
        """The member's active claims, the one that runs out first on top."""
        found = self._items("claims", timeout, state="active")
        return sorted(
            (
                {
                    "id": item["id"],
                    "title": item["title"],
                    "season": item.get("season_number"),
                    "variant": item.get("variant_label") or "",
                    "expires": item.get("expires_at") or "",
                    "url": self._page(item),
                }
                for item in found
            ),
            key=lambda row: _when(row["expires"]),
        )

    def requests(self, timeout: int) -> list[dict[str, Any]]:
        """The open requests nobody has claimed, in the site's order."""
        rows = []
        for item in self._items("requests", timeout, status="open"):
            if item.get("claimed_by"):
                continue
            reward = item.get("reward") or {}
            amount = reward.get("amount")
            rows.append(
                {
                    "title": item.get("title") or item.get("name") or "",
                    "season": item.get("season_number"),
                    "variant": item.get("variant_label") or "",
                    "source": item.get("source_label") or "",
                    "reward": f"{amount:,.10g} {reward.get('unit') or ''}".strip()
                    if isinstance(amount, int | float)
                    else "",
                    "url": _web(item.get("url")) or self._page(item),
                }
            )
        return rows

    def _items(self, path: str, timeout: int, **params: str) -> list[dict[str, Any]]:
        found = self._ask("GET", path, timeout, params={**params, "page_size": "100"})
        items = found.get("items") if isinstance(found, dict) else None
        if not isinstance(items, list):
            raise Enc0reError(f"{self.name} gave an answer it should not")
        return [item for item in items if isinstance(item, dict)]

    @property
    def address(self) -> str:
        return self.url.strip().rstrip("/")

    def _page(self, item: Mapping[str, Any]) -> str:
        kind, tmdb_id = item.get("media_type"), item.get("tmdb_id")
        if kind not in ("movie", "tv") or not isinstance(tmdb_id, int):
            return ""
        return f"{self.address}/title/{kind}/{tmdb_id}"

    def _ask(self, method: str, path: str, timeout: int, **more: Any) -> Any:
        where = path if path.startswith("/") else f"/api/v1/{path}"
        try:
            url = check_url(self.address + quote(where))
        except IndexProblem as error:
            raise Enc0reError(f"{self.name}: {error}") from None
        session = new_http_session()
        try:
            with session.request(
                method,
                url,
                headers={"Authorization": f"Bearer {self.token.strip()}"},
                timeout=timeout,
                # the token is for this address alone
                allow_redirects=False,
                **more,
            ) as reply:
                status = reply.status_code or 0
                if 200 <= status < 300:
                    return reply.json()
                raise Enc0reError(self._refusal(status, reply))
        except niquests.exceptions.JSONDecodeError:
            raise Enc0reError(f"No Enc0re answers at {self.name}'s address") from None
        except niquests.exceptions.RequestException as error:
            LOG.debug(LOG.LOG_SOURCE.BE, f"{self.name}: {scrub_secrets(str(error))}")
            raise Enc0reError(f"{self.name} could not be reached") from None
        finally:
            session.close()

    def _refusal(self, status: int, reply: niquests.Response) -> str:
        try:
            detail = reply.json().get("detail")
        except (niquests.exceptions.JSONDecodeError, AttributeError):
            detail = None
        code = detail.get("code") if isinstance(detail, dict) else None
        if status == 401:
            return f"{self.name} does not accept the token"
        if code == "write_scope_required":
            return f"The token for {self.name} is read-only, so it cannot claim"
        if isinstance(detail, dict) and detail.get("message"):
            return f"{self.name}: {detail['message']}"
        if status == 404:
            return f"No Enc0re 0.5.0 or newer answers at {self.name}'s address"
        return f"{self.name} answered {status}"


def _standing(found: Any) -> Standing:
    title = str(found.get("title") or "")
    if found["problem"]:
        return Standing(title, problem=str(found.get("problem_message") or ""))
    held = found["claim"]
    warnings = []
    if count := found["releases"]:
        warnings.append(
            f"The group already has {count} release{'' if count == 1 else 's'} of it."
        )
    if unlisted := found["unlisted_message"]:
        warnings.append(str(unlisted))
    if found["needs_confirmation"] and not warnings:
        warnings.append("The site wants to be sure before it is claimed.")
    return Standing(
        title,
        variant=str(found["variant_label"] or ""),
        season=found["season_number"],
        claim=held
        and Claim(
            int(held["id"]),
            str(held["member"]),
            bool(held["mine"]),
            str(held.get("expires_at") or ""),
        ),
        blocked="" if held else str(found["blocked_message"] or ""),
        warnings=tuple(warnings),
        work={
            key: found[key]
            for key in ("media_type", "tmdb_id", "season_number", "variant_key")
        },
    )


def _when(expires: str) -> float:
    """A time to sort by; a claim that never runs out goes last."""
    try:
        return datetime.fromisoformat(expires).timestamp()
    except ValueError:
        return float("inf")


def day(expires: str) -> str:
    """The date of a time the site gave."""
    return expires[:10]


def _web(url: object) -> str:
    """An address that is safe to link to."""
    return url if isinstance(url, str) and re.match(r"(?i)https?://", url) else ""


def sites_of(settings: Any) -> list[Enc0re]:
    """The sites to ask, in their order in Settings."""
    return [
        Enc0re(
            one.label or "Enc0re",
            one.base_url,
            one.api_key,
            one.claim,
            one.instance_id,
        )
        for one in settings.enc0re
        if one.enabled and one.base_url and one.api_key
    ]
