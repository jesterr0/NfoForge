"""Who has claimed a release on the group's Enc0re, asked before it goes out."""

from __future__ import annotations

from collections.abc import Iterator
import io
from pathlib import Path
from typing import Any

import pytest

from nfoforge.backend.utils.enc0re_client import Enc0re, Enc0reError
from nfoforge.cli.main import cmd_claims
from nfoforge.config.config import ConfigManager
from nfoforge.config.models import Enc0reSettings
from nfoforge.core.listings import group_work
from nfoforge.enums.automation import JobState
from nfoforge.enums.media_type import MediaType
from tests.enc0re_site import EXPIRES, READS, WRITES, Enc0reSite
from tests.test_core.test_workflow_engine import (  # noqa: F401 - fixtures
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    _workflow,
    config,
    movie,
)

RENEWED = ("POST", "v1/claims/4/renew")


@pytest.fixture
def site() -> Iterator[Enc0reSite]:
    found = Enc0reSite()
    yield found
    found.close()


def _ask(site: Enc0reSite, token: str = WRITES) -> Enc0re:
    return Enc0re("Group", site.url, token)


def _standing(site: Enc0reSite, token: str = WRITES) -> Any:
    return _ask(site, token).standing("Name-GRP", MediaType.MOVIE, "1", 5)


# ------------------------------------------------------------------ the client
def test_a_release_is_claimed_and_the_claim_is_renewed(site: Enc0reSite) -> None:
    free = _standing(site)
    assert free.free and not free.taken and free.name == "The Movie · 1080p"
    assert site.checked == [{"name": "Name-GRP", "media_type": "movie", "tmdb_id": "1"}]
    _ask(site).claim(free, 5)
    assert site.claimed == [
        {
            "media_type": "movie",
            "tmdb_id": 1,
            "season_number": None,
            "variant_key": "res=1080p",
            "confirm": False,
            "confirm_unlisted": False,
        }
    ]
    mine = _standing(site)
    assert mine.claim and mine.claim.mine and not mine.free and not mine.blocked
    _ask(site).renew(mine.claim.claim_id, 5)
    assert site.asked[-1] == RENEWED


def test_what_the_site_warns_about_takes_being_sure(site: Enc0reSite) -> None:
    site.unlisted = "TMDB lists no season 7."
    found = _standing(site)
    assert found.free and found.warnings == ("TMDB lists no season 7.",)
    with pytest.raises(Enc0reError, match="Group: TMDB lists no season 7"):
        _ask(site).claim(found, 5)
    _ask(site).claim(found, 5, sure=True)
    assert len(site.claimed) == 1


def test_what_is_wrong_is_said(site: Enc0reSite) -> None:
    assert _ask(site).test(5) == "ann of My Group"
    with pytest.raises(Enc0reError, match="does not accept the token"):
        _ask(site, "pt_wrong").test(5)
    with pytest.raises(Enc0reError, match="read-only"):
        _ask(site, READS).claim(_standing(site), 5)
    site.versions = ["1.0", "1.2"]
    with pytest.raises(Enc0reError, match="too old"):
        _ask(site).test(5)
    site.broken = True
    with pytest.raises(Enc0reError, match="No Enc0re answers"):
        _ask(site).test(5)
    # the token is not sent in the open
    with pytest.raises(Enc0reError, match="https://"):
        Enc0re("Group", "http://claims.example.org", WRITES).test(5)
    with pytest.raises(Enc0reError, match="could not be reached"):
        Enc0re("Group", "http://127.0.0.1:1", WRITES).test(5)


# ------------------------------------------------------------------ in a run
def _run(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    url: str,
    *,
    claim: bool = False,
    answers: dict[str, Any] | None = None,
    **request: Any,
) -> tuple[Any, bool, str]:
    config.settings.enc0re = [
        Enc0reSettings("Off", False, url, WRITES),
        Enc0reSettings("Group", True, url, WRITES, claim),
    ]
    process = FakeProcess()
    process.uploaded = []
    workflow, sink = _workflow(config, FakeSearch({"42": _row("42")}), process)
    result = workflow.start(_request(movie, **request), answers=answers or {})
    said = "\n".join(getattr(event, "message", "") for event in sink.events)
    return result, bool(process.uploaded), said


def test_a_run_does_not_upload_what_somebody_else_claimed(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    site: Enc0reSite,
) -> None:
    site.owner = "bob"
    result, uploaded, _said = _run(config, movie, site.url, claim=True)
    assert result.state is JobState.FAILED and not uploaded
    assert "bob has claimed The Movie · 1080p on Group until 2027-01-20" in result.error
    assert "--answer claimed:Group=VALUE" in result.error
    assert site.checked == [
        {"name": movie.stem, "media_type": "movie", "tmdb_id": "42"}
    ]

    no = _run(config, movie, site.url, answers={"claimed:Group": False})
    assert no[0].state is JobState.FAILED and not no[1]
    yes = _run(config, movie, site.url, claim=True, answers={"claimed:Group": True})
    assert yes[0].state is JobState.COMPLETE and yes[1]
    assert not site.claimed and RENEWED not in site.asked


def test_what_is_uploaded_is_claimed_when_that_is_turned_on(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    site: Enc0reSite,
) -> None:
    assert _run(config, movie, site.url)[1] and not site.claimed
    site.checked.clear()
    assert not _run(config, movie, site.url, claim=True, dry_run=True)[1]
    assert not site.checked and not site.claimed
    _result, uploaded, said = _run(config, movie, site.url, claim=True)
    assert uploaded and "Claimed The Movie · 1080p on Group" in said
    assert len(site.claimed) == 1 and RENEWED not in site.asked
    _result, uploaded, said = _run(config, movie, site.url, claim=True)
    assert uploaded and "Renewed your claim on Group" in said
    assert len(site.claimed) == 1 and RENEWED in site.asked


@pytest.mark.parametrize("case", ["down", "not ours", "unlisted"])
def test_a_claim_that_cannot_be_made_stops_no_upload(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    site: Enc0reSite,
    case: str,
) -> None:
    url = "http://127.0.0.1:1" if case == "down" else site.url
    site.problem = "Released by another group." if case == "not ours" else ""
    site.unlisted = "TMDB lists no season 7." if case == "unlisted" else ""
    result, uploaded, said = _run(config, movie, url, claim=True)
    assert result.state is JobState.COMPLETE and uploaded and not site.claimed
    expected = {
        "down": "could not be reached",
        "not ours": "Nothing to claim on Group: Released by another group.",
        "unlisted": "Not claimed on Group: TMDB lists no season 7.",
    }
    assert expected[case] in said


# ------------------------------------------------------------------ the list
def test_the_claims_and_open_requests_are_listed(
    config: ConfigManager,  # noqa: F811
    site: Enc0reSite,
) -> None:
    site.owner = "ann"
    config.settings.enc0re = [
        Enc0reSettings("Group", True, site.url + "/", READS, instance_id="a"),
        Enc0reSettings("Gone", True, "http://127.0.0.1:1", READS, instance_id="b"),
    ]
    group, gone = group_work(config)
    # the one that runs out first is on top
    assert [(row["title"], row["expires"]) for row in group["claims"]] == [
        ("The Movie", EXPIRES),
        ("For Ever", ""),
    ]
    assert group["claims"][0]["url"] == f"{site.url}/title/movie/1"
    show, unread = group["requests"]
    assert (show["title"], show["season"], show["reward"]) == (
        "Wanted Show",
        2,
        "125,000 BON",
    )
    assert (unread["title"], unread["reward"], unread["url"]) == ("Unread Name", "", "")
    assert "could not be reached" in gone["error"]

    out = io.StringIO()
    assert cmd_claims(None, config, out, out) != 0  # type: ignore[arg-type]
    text = out.getvalue()
    assert "The Movie" in text and "2027-01-20" in text and "125,000 BON" in text
