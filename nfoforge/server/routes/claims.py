"""The group's Enc0re sites: the member's claims and the open requests, and
who has claimed the release a draft is of.

A site that does not answer is listed with its `error`, so one that is down
hides nothing of the others.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from nfoforge.backend.utils.enc0re_client import (
    Enc0re,
    Enc0reError,
    Standing,
    sites_of,
)
from nfoforge.config.config import ConfigManager
from nfoforge.core.listings import group_work
from nfoforge.server.routes.drafts import _draft
from nfoforge.server.routes.profiles import _config

router = APIRouter(prefix="/api/profiles/{name}")


def _site(config: ConfigManager, site_id: str) -> Enc0re:
    for site in sites_of(config.settings):
        if site.site_id == site_id:
            return site
    raise HTTPException(404, "No such Enc0re site in this profile")


@router.get("/enc0re")
def configured(request: Request, name: str) -> dict[str, int]:
    """How many sites there are to ask. Asks none of them."""
    return {"sites": len(sites_of(_config(request, name).settings))}


@router.get("/claims")
def claims(request: Request, name: str) -> list[dict[str, Any]]:
    """Each site's active claims of the member, and its unclaimed requests."""
    return group_work(_config(request, name))


@router.post("/claims/{site}/{claim}/renew")
def renew(request: Request, name: str, site: str, claim: int) -> dict[str, bool]:
    config = _config(request, name)
    try:
        _site(config, site).renew(claim, config.settings.general.timeout)
    except Enc0reError as error:
        raise HTTPException(502, str(error)) from None
    return {"renewed": True}


class SiteAddress(BaseModel):
    """As typed. A blank token is the one that `id` is saved with, for the
    address it is saved with: it is sent nowhere else."""

    url: str
    api_key: str = ""
    id: str = ""


@router.post("/enc0re/test")
def test_site(request: Request, name: str, body: SiteAddress) -> dict[str, str]:
    """Whose token it is, on which group's site."""
    settings = _config(request, name).settings
    url, token = body.url.strip(), body.api_key.strip()
    if not token and body.id:
        saved = next((x for x in settings.enc0re if x.instance_id == body.id), None)
        if saved is not None and saved.base_url == url:
            token = saved.api_key
    if not url or not token:
        raise HTTPException(409, "Enter its address and API token first")
    try:
        found = Enc0re("The site", url, token).test(settings.general.timeout)
    except Enc0reError as error:
        raise HTTPException(502, str(error)) from None
    return {"found": found}


def _shown(site: Enc0re, ask: Callable[[], Standing]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "site": site.site_id,
        "name": site.name,
        "error": "",
        "warnings": [],
    }
    try:
        standing = ask()
    except Enc0reError as error:
        return row | {"error": str(error)}
    held = standing.claim
    return row | {
        "work": standing.name,
        "problem": standing.problem,
        "blocked": standing.blocked,
        "warnings": list(standing.warnings),
        "free": standing.free,
        "automatic": site.claims_uploads,
        "claim": held
        and {"member": held.member, "mine": held.mine, "expires": held.expires},
    }


@router.get("/drafts/{draft}/claims")
def draft_claims(request: Request, name: str, draft: str) -> list[dict[str, Any]]:
    """Who has claimed the draft's release, by each site."""
    config, asked = _config(request, name), _draft(request, name, draft).claim_query
    sites = sites_of(config.settings)
    if asked is None or not sites:
        return []
    timeout = config.settings.general.timeout

    def show(site: Enc0re) -> dict[str, Any]:
        return _shown(
            site,
            lambda: site.standing(asked.name, asked.media_type, asked.tmdb_id, timeout),
        )

    with ThreadPoolExecutor(max_workers=min(8, len(sites))) as pool:
        return list(pool.map(show, sites))


@router.post("/drafts/{draft}/claims/{site}")
def claim_draft(request: Request, name: str, draft: str, site: str) -> dict[str, Any]:
    """Claim the draft's release, past what the page warned about, or renew
    the member's claim on it."""
    config, asked = _config(request, name), _draft(request, name, draft).claim_query
    found = _site(config, site)
    if asked is None:
        raise HTTPException(409, "It is not known yet what this release is")
    timeout = config.settings.general.timeout

    def ask() -> Standing:
        return found.standing(asked.name, asked.media_type, asked.tmdb_id, timeout)

    try:
        standing = ask()
        if standing.claim is not None and standing.claim.mine:
            found.renew(standing.claim.claim_id, timeout)
        elif standing.free:
            found.claim(standing, timeout, sure=True)
        else:
            held = standing.claim
            raise HTTPException(
                409,
                f"{held.member} has claimed it by now"
                if held
                else standing.blocked or standing.problem or "It cannot be claimed",
            )
    except Enc0reError as error:
        raise HTTPException(502, str(error)) from None
    return _shown(found, ask)
