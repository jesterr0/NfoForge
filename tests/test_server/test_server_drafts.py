"""Drafts over HTTP: worked on in the background, changed, and uploaded."""

from __future__ import annotations

import io
import json
from pathlib import Path
import threading
import time
from typing import Any
import zipfile

from fastapi.testclient import TestClient
import pytest

from nfoforge.backend.jobs import load_job
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.core.listings import usual_trackers
from nfoforge.core.profile_settings import save_preset
from nfoforge.core.workflow.engine import Workflow
from nfoforge.enums.automation import JobState
from nfoforge.enums.image_host import ImageHost
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.packages.custom_types import ImageHostRef
from nfoforge.server.app import create_app
from nfoforge.server.settings import ServerSettings
from tests.enc0re_site import WRITES, Enc0reSite
from tests.test_core.test_draft import NamedProcess
from tests.test_core.test_workflow_engine import FakeSearch, _row, movie
from tests.test_server.test_server_runs import _ended, _wait

__all__ = ["movie"]  # fixture

DRAFTS = "/api/profiles/config/drafts"


@pytest.fixture(autouse=True)
def profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )
    beside = tmp_path / "beside_the_executable"
    beside.mkdir()
    monkeypatch.setattr("nfoforge.config.layout_apply.CURRENT_DIR", beside)
    for module in ("steps", "preflight"):
        for check in ("tracker_profile_problems", "missing_nfo_templates"):
            monkeypatch.setattr(
                f"nfoforge.core.workflow.{module}.{check}", lambda *_a: []
            )
    assert main(["--no-input", "setup", "--no-import"], io.StringIO()) == 0
    return default_paths().user_configs / "config.toml"


@pytest.fixture
def process(monkeypatch: pytest.MonkeyPatch) -> NamedProcess:
    """The upload backend of every draft and run."""
    fake = NamedProcess()

    def workflow(config: Any, **kwargs: Any) -> Workflow:
        backends: Any = {
            "process_backend": fake,
            "search_backend": FakeSearch({"1": _row("1"), "2": _row("2")}),
        }
        return Workflow(config, **backends, **kwargs)

    monkeypatch.setattr("nfoforge.server.drafts.Workflow", workflow)
    return fake


def _client(tmp_path: Path) -> TestClient:
    settings = ServerSettings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "x")
    return TestClient(create_app(settings), base_url="http://localhost")


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return _client(tmp_path)


def _settled(client: TestClient, draft: str) -> dict[str, Any]:
    body: dict[str, Any] = {}

    def done() -> bool:
        nonlocal body
        body = client.get(f"{DRAFTS}/{draft}").json()
        return body["state"] != "working"

    _wait(done, 20)
    return body


def _create(client: TestClient, movie: Path, **options: Any) -> str:
    body = {
        "path": str(movie),
        "trackers": ["ATH"],
        "rename": False,
        "no_screenshots": True,
        "prompt_tokens": {"prompt_notes": "x"},
    }
    response = client.post(DRAFTS, json=body | options)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_a_draft_from_start_to_upload(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    draft = _create(client, movie)
    body = _settled(client, draft)
    assert body["state"] == "needs_input"
    question = body["parts"]["match"]["question"]
    assert [option["value"] for option in question["options"]] == ["1", "2"]
    (row,) = client.get(DRAFTS).json()
    assert (row["id"], row["state"]) == (draft, "needs_input")

    url = f"{DRAFTS}/{draft}"
    assert client.post(f"{url}/upload", json={}).status_code == 409
    wrong = client.patch(url, json={"answers": {"search_result": "9"}})
    assert wrong.status_code == 422
    assert client.patch(url, json={"dry_run": True}).status_code == 422
    assert client.patch(url, json={"screenshot_count": 0}).status_code == 422
    assert (
        client.patch(url, json={"answers": {"search_result": "2"}}).status_code == 200
    )
    assert _settled(client, draft)["ready"]

    assert client.get(f"{url}/nfo/NOPE").status_code == 404
    edited = client.put(f"{url}/nfo/AITHER", json={"nfo": "mine"})
    assert edited.json()["edited"]

    run = client.post(f"{url}/upload", json={"trackers": ["ATH"]})
    assert run.status_code == 200, run.text
    outcome = _ended(client, run.json()["id"])["outcome"]
    assert outcome["state"] == "complete", outcome
    assert outcome["trackers"] == {"Aither": "uploaded"}
    assert list(process.edits.values()) == ["mine"]
    assert client.get(DRAFTS).json() == []
    assert client.patch(url, json={"release_notes": "x"}).status_code == 409


def test_a_draft_waits_for_a_run_before_it_is_worked_on(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    assert _settled(client, draft)["ready"]
    go = threading.Event()
    runs = client.app.state.runs  # type: ignore[attr-defined]
    run = runs.start("config", "Other", lambda _ask, _sink: go.wait(20))
    try:
        url = f"{DRAFTS}/{draft}"
        client.patch(url, json={"release_notes": "New."})
        body = client.get(url).json()
        assert (body["state"], body["blocked_by"]) == ("working", "Other")
    finally:
        go.set()
    _wait(lambda: run.ended)
    assert _settled(client, draft)["ready"]


def test_an_upload_waits_for_the_one_that_goes_on(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    assert _settled(client, draft)["ready"]
    go = threading.Event()
    runs = client.app.state.runs  # type: ignore[attr-defined]
    runs.start("config", "Other", lambda _ask, _sink: go.wait(20))
    url = f"{DRAFTS}/{draft}"
    try:
        sent = client.post(f"{url}/upload", json={"trackers": ["AITHER"]})
        assert sent.json() == {"queued": True}
        body = client.get(url).json()
        assert (body["queued"], body["approved"]) == (True, ["AITHER"])
        # taken back it does not go out, and pressed again it does
        client.delete(f"{url}/approve")
        body = client.get(url).json()
        assert (body["queued"], body["approved"]) == (False, None)
        client.post(f"{url}/upload", json={"trackers": ["AITHER"]})
        assert process.uploaded == []
    finally:
        go.set()
    _wait(lambda: process.uploaded == ["Aither"])
    _wait(lambda: client.get(DRAFTS).json() == [])


@pytest.mark.parametrize("change", [True, False])
def test_one_taken_back_or_changed_is_only_approved_again(
    client: TestClient, process: NamedProcess, movie: Path, change: bool
) -> None:
    """Approving is for later: it must not go out for having waited before."""
    draft = _create(client, movie, tmdb_id="2")
    assert _settled(client, draft)["ready"]
    go = threading.Event()
    runs = client.app.state.runs  # type: ignore[attr-defined]
    run = runs.start("config", "Other", lambda _ask, _sink: go.wait(20))
    url = f"{DRAFTS}/{draft}"
    try:
        client.post(f"{url}/upload", json={"trackers": ["AITHER"]})
        if change:
            client.patch(url, json={"no_inject": True})
        else:
            client.delete(f"{url}/approve")
        assert not client.get(url).json()["queued"]
        if not change:
            assert client.post(f"{url}/approve", json={}).status_code == 200
    finally:
        go.set()
    _wait(lambda: run.ended)
    assert _settled(client, draft)["ready"]
    if change:
        assert client.post(f"{url}/approve", json={}).status_code == 200
    time.sleep(0.3)
    body = client.get(url).json()
    assert (body["state"], body["queued"]) == ("ready", False)
    assert body["approved"]
    assert process.uploaded == []


def test_a_draft_is_found_by_a_new_server(
    client: TestClient, process: NamedProcess, movie: Path, tmp_path: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    _settled(client, draft)
    again = _client(tmp_path)
    (row,) = again.get(DRAFTS).json()
    assert (row["id"], row["state"]) == (draft, None)
    assert _settled(again, draft)["ready"]
    assert again.get("/api/profiles/config/jobs").json()[0]["state"] == "draft"


def test_two_drafts_do_not_mix(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    other = movie.with_name("The.Movie.2024.2160p.WEB-DL.x265-OTHER.mkv")
    other.write_bytes(movie.read_bytes())
    drafts = [_create(client, path, tmdb_id="2") for path in (movie, other)]
    for _ in range(2):
        for draft, path in zip(drafts, (movie, other), strict=True):
            assert _settled(client, draft)["ready"]
            nfo = client.get(f"{DRAFTS}/{draft}/nfo/AITHER").json()
            assert nfo["made"].startswith(path.stem)
            client.patch(f"{DRAFTS}/{draft}", json={"release_notes": "New."})


def test_a_changed_profile_works_the_draft_out_again(
    client: TestClient, process: NamedProcess, movie: Path, profile: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    _settled(client, draft)
    checks = process.checks
    # what is only kept for reuse changes nothing about it
    text = profile.read_text(encoding="utf-8") + "\n[presets.other]\nreview = true\n"
    profile.write_text(text, "utf-8")
    assert _settled(client, draft)["ready"]
    assert process.checks == checks
    assert "\ntimeout = 60" in text
    profile.write_text(text.replace("\ntimeout = 60", "\ntimeout = 61"), "utf-8")
    assert _settled(client, draft)["ready"]
    assert process.checks == checks + 1


def test_the_stream_sends_what_changed_until_the_draft_is_gone(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    seq = _settled(client, draft)["seq"]
    url = f"{DRAFTS}/{draft}"
    client.patch(url, json={"release_notes": "New."})
    _settled(client, draft)
    threading.Timer(0.5, lambda: client.delete(url)).start()
    with client.stream("GET", f"{url}/stream", params={"after": seq}) as response:
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    views = [json.loads(line.removeprefix("data: ")) for line in lines]
    assert set(views[0]["parts"]) == {"notes", "review"}
    assert views[-1]["state"] == "closed"


def test_delete_and_what_is_not_a_draft(
    client: TestClient, process: NamedProcess, movie: Path, tmp_path: Path
) -> None:
    missing = client.post(DRAFTS, json={"path": str(tmp_path / "no.mkv")})
    assert missing.status_code == 422
    draft = _create(client, movie, tmdb_id="2")
    _settled(client, draft)
    config = client.app.state.profiles.load("config")  # type: ignore[attr-defined]
    path = Path(config.settings.general.working_dir) / "jobs" / draft
    assert load_job(path).state is JobState.DRAFT
    assert client.delete(f"{DRAFTS}/{draft}").status_code == 200
    assert not path.exists()
    assert movie.exists()
    assert client.get(f"{DRAFTS}/{draft}").status_code == 404


def test_what_a_release_can_be_set_to(client: TestClient) -> None:
    options = client.get("/api/profiles/config/release-options").json()
    assert "IMAX" in options["choices"]["frame_size"]
    bluray = next(q for q in options["choices"]["quality"] if q["value"] == "BLURAY")
    assert (bluray["label"], bluray["disc"], bluray["web"]) == ("BluRay", True, False)
    assert options["image_hosts"][-1] == "Disabled"
    assert isinstance(options["templates"], list)
    assert options["clients"] == []


def test_release_notes_are_kept_in_the_profile(
    client: TestClient, process: NamedProcess, movie: Path, profile: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    _settled(client, draft)
    checks = process.checks
    url = "/api/profiles/config/release-notes"
    text = 'Line one\nLine "two"'
    kept = client.put(f"{url}/Thanks%20to%20A/B", json={"text": text})
    assert kept.json()["notes"]["Thanks to A/B"] == text
    options = client.get("/api/profiles/config/release-options").json()
    assert options["notes"]["Thanks to A/B"] == text
    assert client.put(f"{url}/%20", json={"text": "x"}).status_code == 422
    assert _settled(client, draft)["ready"]
    assert process.checks == checks  # the draft is as it was
    left = client.delete(f"{url}/Thanks%20to%20A/B").json()["notes"]
    assert "Thanks to A/B" not in left


def test_a_template_must_exist_and_the_upload_is_named(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    _settled(client, draft)
    url = f"{DRAFTS}/{draft}"
    refused = client.patch(url, json={"tracker_templates": {"AITHER": "nope"}})
    assert refused.status_code == 422
    assert client.post(f"{url}/undo-rename").status_code == 409
    assert client.get(url).json()["run"] is None
    run = client.post(f"{url}/upload", json={}).json()["id"]
    _ended(client, run)
    body = client.get(url).json()
    assert (body["state"], body["run"]) == ("closed", run)


def test_approved_drafts_go_out_in_order_past_one_that_cannot(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    paths = [movie]
    for group in ("BAD", "TWO"):
        paths.append(movie.with_name(f"The.Movie.2024.1080p.BluRay.x264-{group}.mkv"))
        paths[-1].write_bytes(movie.read_bytes())
    drafts = [_create(client, path, tmdb_id="2") for path in paths]
    assert client.post(f"{DRAFTS}/approved/upload").json() == {"added": 0}
    for draft in drafts:
        assert _settled(client, draft)["ready"]
        approved = client.post(f"{DRAFTS}/{draft}/approve", json={})
        assert approved.json()["approved"] == ["AITHER"]
    rows = {row["id"]: row for row in client.get(DRAFTS).json()}
    assert all(rows[draft]["approved_at"] for draft in drafts)

    # it is there by the time the second one's turn comes
    sent: list[str] = []
    check = process.dupe_checks

    async def dupe_checks(*args: Any, **kwargs: Any) -> Any:
        context_name = str(kwargs) + str(args)
        process.dupes = ["Other"] if "BAD" in context_name else []
        return await check(*args, **kwargs)

    process.dupe_checks = dupe_checks  # type: ignore[method-assign]
    upload = process.process_trackers

    def process_trackers(**kwargs: Any) -> None:
        sent.append(kwargs["context"].media_input.require_input_path().name)
        upload(**kwargs)

    process.process_trackers = process_trackers  # type: ignore[method-assign]
    assert client.post(f"{DRAFTS}/approved/upload").json() == {"added": 3}
    runs = client.app.state.runs  # type: ignore[attr-defined]
    _wait(lambda: len(runs.all()) == 3 and all(run.ended for run in runs.all()), 30)
    assert sent == [paths[0].name, paths[2].name]
    (left,) = client.get(DRAFTS).json()
    assert left["id"] == drafts[1]
    assert left["approved_at"] is None
    assert "may already have" in left["error"]


def test_the_queue_can_be_stopped_and_an_approval_taken_back(
    client: TestClient, process: NamedProcess, movie: Path, tmp_path: Path
) -> None:
    draft = _create(client, movie, tmdb_id="2")
    assert _settled(client, draft)["ready"]
    client.post(f"{DRAFTS}/{draft}/approve", json={"trackers": ["ATH"]})
    # another server reads the approval from disk
    assert _client(tmp_path).get(DRAFTS).json()[0]["approved_at"]

    go = threading.Event()
    runs = client.app.state.runs  # type: ignore[attr-defined]
    runs.start("config", "Other", lambda _ask, _sink: go.wait(20))
    try:
        assert client.post(f"{DRAFTS}/approved/upload").json() == {"added": 1}
        assert client.get(f"{DRAFTS}/{draft}").json()["queued"]
        client.post(f"{DRAFTS}/approved/stop")
        body = client.get(f"{DRAFTS}/{draft}").json()
        assert (body["queued"], body["approved"]) == (False, ["AITHER"])
    finally:
        go.set()
    body = client.delete(f"{DRAFTS}/{draft}/approve").json()
    assert body["approved"] is None
    assert not process.uploaded


def test_a_profile_can_upload_without_a_review(
    client: TestClient, process: NamedProcess, movie: Path, profile: Path
) -> None:
    text = profile.read_text(encoding="utf-8")
    assert "review_uploads = true" in text
    profile.write_text(
        text.replace("review_uploads = true", "review_uploads = false"), "utf-8"
    )
    # one start says otherwise
    kept = _create(client, movie, tmdb_id="2", review=True)
    assert _settled(client, kept)["ready"]
    assert not client.get(f"{DRAFTS}/{kept}").json()["by_itself"]
    client.delete(f"{DRAFTS}/{kept}")

    _create(client, movie, tmdb_id="2")
    runs = client.app.state.runs  # type: ignore[attr-defined]
    _wait(lambda: bool(runs.all()) and all(run.ended for run in runs.all()), 20)
    assert process.uploaded == ["Aither"]
    assert client.get(DRAFTS).json() == []


def test_an_uploaded_release_is_extended_settled_renamed_and_deleted(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    jobs = DRAFTS.replace("/drafts", "/jobs")
    draft = _create(client, movie, tmdb_id="2")
    # not while it is a draft
    assert client.post(f"{jobs}/{draft}/extend").json()["archive"] is None
    assert client.put(f"{jobs}/{draft}/name", json={"name": "x"}).status_code == 409
    assert client.delete(f"{jobs}/{draft}").status_code == 409
    assert _settled(client, draft)["ready"]
    client.post(f"{DRAFTS}/{draft}/upload", json={})
    _wait(lambda: client.get(f"{jobs}/{draft}").json()["state"] == "complete", 20)

    assert client.get(f"{jobs}/{draft}").json()["archived"]
    named = client.put(f"{jobs}/{draft}/name", json={"name": "  My  release "})
    assert named.json() == {"name": "My release"}
    assert client.put(f"{jobs}/{draft}/name", json={"name": " "}).status_code == 422
    nothing = client.post(f"{jobs}/{draft}/settle", json={"trackers": {"HUNO": True}})
    assert nothing.status_code == 422
    # this process leaves no torrent to send on
    refused = client.post(f"{jobs}/{draft}/extend")
    assert refused.status_code == 409 and "torrent" in refused.json()["detail"]
    assert client.delete(f"{jobs}/{draft}").status_code == 200
    assert client.get(jobs).json() == []
    assert client.delete(f"{jobs}/{draft}").status_code == 404


def test_a_template_is_previewed_with_a_draft_and_renamed_in_it(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    """The text being written, filled in from the release; changes nothing."""
    for name in ("mine", "other"):
        client.post("/api/templates", json={"name": name})
    preview = "/api/profiles/config/templates/preview"
    draft = _create(client, movie, trackers=["ATH", "HUNO"])
    body = {"text": "{{ nope }}", "template": "mine", "draft": draft}
    _settled(client, draft)  # it asks which movie it is
    refused = client.post(preview, json=body)
    assert refused.status_code == 409 and "open it" in refused.json()["detail"]
    client.patch(f"{DRAFTS}/{draft}", json={"answers": {"search_result": "2"}})
    client.patch(
        f"{DRAFTS}/{draft}",
        json={"tracker_templates": {"HUNO": "mine", "AITHER": "other"}},
    )
    before = _settled(client, draft)
    assert before["ready"], before
    shown = client.post(preview, json=body).json()
    assert shown["tracker"] == str(TrackerSelection.HUNO) and not shown["waiting"]
    assert shown["output"] == f"{{{{ nope }}}}: {movie.stem}"
    assert shown["unknown"] == ["nope"]
    after = _settled(client, draft)
    assert after["seq"] == before["seq"]

    renamed = client.post("/api/templates/mine/rename", json={"name": "ours"})
    assert renamed.status_code == 200, renamed.text
    picked = _settled(client, draft)["request"]["tracker_templates"]
    assert sorted(picked.values()) == ["other", "ours"]


def test_a_draft_not_opened_yet_follows_a_renamed_template(
    client: TestClient, process: NamedProcess, movie: Path, tmp_path: Path
) -> None:
    client.post("/api/templates", json={"name": "mine"})
    draft = _create(client, movie, tmdb_id="2")
    client.patch(f"{DRAFTS}/{draft}", json={"tracker_templates": {"AITHER": "mine"}})
    _settled(client, draft)
    later = _client(tmp_path)
    assert later.get(DRAFTS).json()[0]["state"] is None
    later.post("/api/templates/mine/rename", json={"name": "ours"})
    picked = _settled(later, draft)["request"]["tracker_templates"]
    assert list(picked.values()) == ["ours"]


def test_an_upload_cut_off_by_a_restart_is_opened_again(
    client: TestClient, process: NamedProcess, movie: Path, tmp_path: Path
) -> None:
    """Without the trackers that have it, and never on its way by itself."""
    draft = _create(client, movie, tmdb_id="2", trackers=["ATH", "HUNO"])
    assert _settled(client, draft)["ready"]
    state: Any = client.app.state  # type: ignore[attr-defined]
    open_draft = state.drafts._open[draft]
    # what is on disk from the moment it is being sent
    open_draft.prepare_upload(["AITHER", "HUNO"])

    after = _client(tmp_path)
    jobs = DRAFTS.replace("/drafts", "/jobs")
    job = after.get(f"{jobs}/{draft}").json()
    assert job["state"] == "running"
    assert [row["name"] for row in job["cut_off_trackers"]] == ["AITHER", "HUNO"]

    url = f"{jobs}/{draft}/reopen"
    assert after.post(url, json={"there": ["LST"]}).status_code == 422
    everywhere = after.post(url, json={"there": ["AITHER", "HUNO"]})
    assert everywhere.status_code == 409
    opened = after.post(url, json={"there": ["AITHER"]})
    assert opened.status_code == 200, opened.text
    body = _settled(after, draft)
    assert body["ready"] and "closed while" in body["error"]
    assert [row["name"] for row in body["parts"]["review"]["details"]["trackers"]] == [
        "HUNO"
    ]
    assert body["approved"] is None and not process.uploaded
    assert after.post(url, json={"there": []}).status_code == 409


def test_a_draft_says_who_claimed_it_and_claims_it(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    site = Enc0reSite()
    try:
        path = "/api/profiles/config/settings"
        row = {
            "label": "Group",
            "enabled": True,
            "base_url": site.url,
            "api_key": WRITES,
            "claim": False,
        }
        saved = client.put(
            path,
            json={
                "version": client.get(path).json()["version"],
                "changes": {"enc0re.instances": [row]},
            },
        )
        assert saved.status_code == 200, saved.text
        assert client.get("/api/profiles/config/enc0re").json() == {"sites": 1}
        draft = _create(client, movie, tmdb_id="2")
        _settled(client, draft)
        claims = f"/api/profiles/config/drafts/{draft}/claims"
        (free,) = client.get(claims).json()
        assert free["free"] and free["claim"] is None and free["error"] == ""
        assert site.checked[0]["name"] == movie.stem
        now = client.post(f"{claims}/{free['site']}").json()
        assert now["claim"]["mine"] and len(site.claimed) == 1
        client.post(f"{claims}/{free['site']}")
        assert ("POST", "v1/claims/4/renew") in site.asked
        (group,) = client.get("/api/profiles/config/claims").json()
        renew = f"/api/profiles/config/claims/{group['site']}"
        assert client.post(f"{renew}/{group['claims'][0]['id']}/renew").is_success
        assert client.post(f"{renew}/99/renew").status_code == 502
        site.owner = "bob"
        assert client.post(f"{claims}/{free['site']}").status_code == 409
        assert client.post(f"{claims}/other").status_code == 404

        # a saved token goes nowhere but its own address
        test = "/api/profiles/config/enc0re/test"
        known = {"id": free["site"]}
        found = client.post(test, json={**known, "url": site.url}).json()
        assert found == {"found": "ann of My Group"}
        elsewhere = client.post(test, json={**known, "url": f"{site.url}/x"})
        assert elsewhere.status_code == 409
        assert WRITES not in client.get(path).text
    finally:
        site.close()


def test_the_trackers_picked_are_remembered_for_the_next_release(
    client: TestClient, process: NamedProcess, movie: Path, profile: Path
) -> None:
    load = client.app.state.profiles.load  # type: ignore[attr-defined]

    def ticked() -> set[TrackerSelection]:
        trackers = load("config").settings.trackers.by_selection()
        return {tracker for tracker, info in trackers.items() if info.enabled}

    _create(client, movie, trackers=["ATH", "PTP", "SHRI"])
    first = {
        TrackerSelection.AITHER,
        TrackerSelection.PASS_THE_POPCORN,
        TrackerSelection.SHARE_ISLAND,
    }
    assert ticked() == first
    save_preset(profile, "one", {"trackers": ["HUNO"]})
    _create(client, movie, preset="one", trackers=["HUNO"])
    assert ticked() == first
    _create(client, movie, trackers=["HUNO"])
    assert ticked() == {TrackerSelection.HUNO}


def test_a_ticked_tracker_with_uploads_off_needs_no_credentials(
    client: TestClient,
) -> None:
    config = client.app.state.profiles.load("config")  # type: ignore[attr-defined]
    aither = config.settings.trackers.aither
    aither.enabled = True
    assert "ATH" not in usual_trackers(config)
    aither.upload_enabled = False
    assert usual_trackers(config) == ["ATH"]


def test_the_files_of_a_finished_release_are_downloaded(
    client: TestClient,
    process: NamedProcess,
    movie: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def make(**kwargs: Any) -> None:
        for name, data in kwargs["process_dict"].items():
            tracker = TrackerSelection(name)
            data["path"].write_bytes(b"torrent of " + name.encode())
            data["path"].with_suffix(".nfo").write_text("the nfo", encoding="utf-8")
            kwargs["context"].shared_data.tracker_release_data[tracker] = {
                "title": "The title",
                "nfo": "the nfo",
            }
            kwargs["run_outcome_cb"](tracker, TrackerRunOutcome.UPLOAD_DISABLED)

    monkeypatch.setattr(process, "process_trackers", make)
    draft = _create(client, movie, tmdb_id="2")
    _settled(client, draft)
    jobs = "/api/profiles/config/jobs"
    assert client.get(f"{jobs}/{draft}/files").status_code == 404
    run = client.post(f"{DRAFTS}/{draft}/upload", json={"trackers": ["AITHER"]})
    job = _ended(client, run.json()["id"])["outcome"]["job"]

    files = f"{jobs}/{job}/files"
    listed = client.get(files).json()
    assert "General" in listed["mediainfo"]
    assert listed["trackers"] == [
        {
            "name": "AITHER",
            "label": "Aither",
            "title": "The title",
            "torrent": True,
            "nfo": "the nfo",
            "uploaded": False,
            "by_hand": False,
        }
    ]
    torrent = client.get(f"{files}/AITHER/torrent")
    assert torrent.content == b"torrent of Aither"
    assert torrent.headers["cache-control"] == "no-store"
    assert f"{movie.stem}.torrent" in torrent.headers["content-disposition"]
    packed = zipfile.ZipFile(io.BytesIO(client.get(f"{files}/all.zip").content))
    assert set(packed.namelist()) == {
        f"Aither/{movie.stem}.torrent",
        f"Aither/{movie.stem}.nfo",
        "Aither/title.txt",
        "mediainfo.txt",
    }
    for wrong in ("HUNO/torrent", "..%2F..%2Fjob/nfo", "AITHER/json"):
        assert client.get(f"{files}/{wrong}").status_code in (404, 422)

    # said to be uploaded by hand, taken back, and said again
    by_hand = f"{jobs}/{job}/uploaded"
    assert client.put(f"{by_hand}/HUNO", json={"uploaded": True}).status_code == 422
    undo = client.put(f"{by_hand}/AITHER", json={"uploaded": False})
    assert undo.status_code == 422
    for there in (True, False, True):
        said = client.put(f"{by_hand}/AITHER", json={"uploaded": there})
        assert said.status_code == 200, said.text
        (row,) = said.json()["trackers"]
        assert (row["uploaded"], row["by_hand"]) == (there, there)
        assert (row["title"], row["nfo"]) == ("The title", "the nfo")
        saved = client.get(f"{jobs}/{job}").json()
        assert saved["uploaded_trackers"] == (["AITHER"] if there else [])
        assert saved["summary"]["uploaded_trackers"] == (["Aither"] if there else [])
        assert saved["summary"]["trackers"] == ([] if there else ["Aither"])

    # the job has the NFO still once the working files are cleaned up
    for path in (movie.parent.parent).rglob("aither/*"):
        path.unlink()
    for path in default_paths().state_root.rglob("aither/*"):
        path.unlink()
    (left,) = client.get(files).json()["trackers"]
    assert (left["torrent"], left["nfo"]) == (False, "the nfo")
    assert client.get(f"{files}/AITHER/torrent").status_code == 404
    assert client.get(f"{files}/AITHER/nfo").text == "the nfo"


def test_the_image_host_picked_is_remembered_for_the_next_release(
    client: TestClient,
    process: NamedProcess,
    movie: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hosts = {ImageHostRef(ImageHost.PIXHOST), ImageHostRef(ImageHost.IMAGE_BOX)}
    for module in ("core.trackers.image_hosts", "core.workflow.steps"):
        monkeypatch.setattr(
            f"nfoforge.{module}.available_image_hosts", lambda *_a: hosts
        )
    shots = tmp_path / "shots"
    shots.mkdir()
    (shots / "1.png").write_bytes(b"png")
    draft = _create(client, movie, tmdb_id="2")
    own = {"no_screenshots": False, "screenshot_dir": str(shots)}
    client.patch(f"{DRAFTS}/{draft}", json=own)
    review = _settled(client, draft)["parts"]["review"]
    assert review["details"]["hosts"] == {"AITHER": "Disabled"}, review

    picked = {"tracker_hosts": {"AITHER": "Pixhost"}}
    changed = client.patch(f"{DRAFTS}/{draft}", json=picked)
    assert changed.status_code == 200, changed.text
    review = _settled(client, draft)["parts"]["review"]
    pixhost = str(ImageHostRef(ImageHost.PIXHOST))
    assert review["details"]["hosts"] == {"AITHER": pixhost}, review["problem"]
    load = client.app.state.profiles.load  # type: ignore[attr-defined]
    assert load("config").settings.trackers.last_used_image_host == {}
    run = client.post(f"{DRAFTS}/{draft}/upload", json={"trackers": ["AITHER"]})
    assert run.status_code == 200, run.text
    _ended(client, run.json()["id"])
    assert load("config").settings.trackers.last_used_image_host == {
        TrackerSelection.AITHER: ImageHostRef(ImageHost.PIXHOST)
    }


def test_a_profile_in_use_is_not_deleted_and_its_drafts_stay(
    client: TestClient, process: NamedProcess, movie: Path, profile: Path
) -> None:
    other = {"name": "other", "copy_of": "config"}
    assert client.post("/api/profiles", json=other).is_success
    draft = _create(client, movie)
    _settled(client, draft)
    done = threading.Event()
    runs = client.app.state.runs  # type: ignore[attr-defined]
    runs.start("config", "Something", lambda *_args: done.wait(20))
    try:
        refused = client.delete("/api/profiles/config")
        assert refused.status_code == 409
        assert "Something is running" in refused.json()["detail"]
        assert profile.exists()
    finally:
        done.set()
    _wait(lambda: not runs.busy(), 20)
    assert client.delete("/api/profiles/config").is_success
    # both use the same working folder, which still has it
    rows = client.get("/api/profiles/other/drafts").json()
    assert [row["id"] for row in rows] == [draft]
