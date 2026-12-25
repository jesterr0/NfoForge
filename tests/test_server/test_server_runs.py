"""Uploading from the web UI: runs, their questions, resuming jobs, browsing."""

from __future__ import annotations

import http.client
import io
import json
from pathlib import Path
import threading
import time
from typing import Any

from fastapi.testclient import TestClient
import pytest

from nfoforge.backend.jobs import build_job, save_job
from nfoforge.backend.jobs.models import JobSummary
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.backend.utils import cancellation
from nfoforge.cli import serve
from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.core.workflow.answers import AnswerError
from nfoforge.core.workflow.decisions import DECLINED, Decision, DecisionKind
from nfoforge.core.workflow.engine import WorkflowResult
from nfoforge.core.workflow.events import LogLine, ProgressEvent, StageStarted
from nfoforge.core.workflow.stages import Stage
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import ProcessCancelled
from nfoforge.server.app import create_app
from nfoforge.server.questions import file_link, files_of, question_payload
from nfoforge.server.runs import NoQuestion, RunBusy, Runs
from nfoforge.server.settings import ServerSettings

CHOICE = Decision(
    DecisionKind.SEARCH_RESULT,
    "Which is it?",
    options=("1", "2"),
    default="1",
    context={"labels": {"1": "Movie (2024)", "2": "Movie (1990)"}},
)


def _wait(condition: Any, timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise AssertionError("timed out")
        time.sleep(0.01)


# --------------------------------------------------------------------------
# Runs, without HTTP
# --------------------------------------------------------------------------
def _asking_job(answers: list[Any]) -> Any:
    def job(ask: Any, sink: Any) -> WorkflowResult:
        sink.emit(StageStarted("input"))
        sink.emit(ProgressEvent("input", "reading", 1, 2))
        answers.append(ask(CHOICE))
        sink.emit(LogLine("done"))
        return WorkflowResult(JobState.COMPLETE, Stage.PROCESS)

    return job


def test_a_question_waits_for_its_answer() -> None:
    runs = Runs()
    given: list[Any] = []
    run = runs.start("config", "Movie", _asking_job(given))
    _wait(lambda: run.state == "waiting")
    view = runs.snapshot(run)
    assert view["question"] is CHOICE
    assert view["progress"] is None  # cleared while it waits

    with pytest.raises(AnswerError):
        runs.answer(run, CHOICE.id, "3")
    with pytest.raises(NoQuestion):
        runs.answer(run, "rename", True)
    runs.answer(run, CHOICE.id, "2")
    _wait(lambda: run.ended)

    assert given == ["2"]
    events = runs.snapshot(run)["events"]
    kinds = [event["kind"] for event in events]
    assert kinds == ["stage_started", "question", "answered", "log"]
    assert all(run.started_at <= event["at"] for event in events)
    assert runs.snapshot(run)["outcome"]["state"] == "complete"


def test_one_run_at_a_time() -> None:
    runs = Runs()
    run = runs.start("config", "One", _asking_job([]))
    _wait(lambda: run.state == "waiting")
    with pytest.raises(RunBusy):
        runs.start("config", "Two", _asking_job([]))
    runs.stop(run)
    _wait(lambda: run.ended)
    runs.start("config", "Two", _asking_job([]))


def test_stopping_declines_the_question() -> None:
    runs = Runs()
    given: list[Any] = []
    run = runs.start("config", "Movie", _asking_job(given))
    _wait(lambda: run.state == "waiting")
    runs.stop(run)
    _wait(lambda: run.ended)
    assert given == [DECLINED]


def test_stopping_while_working_declines_the_next_question() -> None:
    runs = Runs()
    go = threading.Event()
    given: list[Any] = []

    def job(ask: Any, sink: Any) -> WorkflowResult:
        go.wait(5)
        given.append(ask(CHOICE))
        return WorkflowResult(JobState.FAILED, Stage.INPUT)

    run = runs.start("config", "Movie", job)
    assert not runs.stopping()
    runs.stop(run)
    assert run.state == "stopping"
    assert runs.stopping()  # an upload looks at it before each tracker
    go.set()
    _wait(lambda: run.ended)
    assert given == [DECLINED]


def test_cancelling_reaches_the_work_and_declines_its_question() -> None:
    runs = Runs()
    given: list[Any] = []

    def job(ask: Any, sink: Any) -> WorkflowResult:
        with pytest.raises(ProcessCancelled):
            cancellation.sleep(30)
        given.append(ask(CHOICE))
        return WorkflowResult(JobState.FAILED, Stage.PROCESS)

    run = runs.start("config", "Movie", job)
    assert not runs.snapshot(run)["cancelled"]
    runs.cancel(run)
    assert runs.stopping()
    _wait(lambda: run.ended)
    assert given == [DECLINED]
    assert runs.snapshot(run)["cancelled"]


def test_cancelling_a_run_that_ended_changes_nothing() -> None:
    runs = Runs()
    run = runs.start(
        "config", "Movie", lambda *_: WorkflowResult(JobState.COMPLETE, Stage.PROCESS)
    )
    _wait(lambda: run.ended)
    runs.cancel(run)
    assert not runs.snapshot(run)["cancelled"]


def test_a_run_that_raises_ends_failed() -> None:
    runs = Runs()

    def job(ask: Any, sink: Any) -> WorkflowResult:
        raise RuntimeError("boom")

    run = runs.start("config", "Movie", job)
    _wait(lambda: run.ended)
    outcome = runs.snapshot(run)["outcome"]
    assert outcome["state"] == "failed"
    assert outcome["error"] == (
        "NfoForge ran into an unexpected error: boom. The log has the details."
    )


# --------------------------------------------------------------------------
# questions for the page
# --------------------------------------------------------------------------
def test_question_payload_shapes() -> None:
    assert question_payload(CHOICE)["options"][1] == {
        "value": "2",
        "label": "Movie (1990)",
    }
    rename = Decision(
        DecisionKind.RENAME, "Rename?", default=True, context={"matches": {"a": "b"}}
    )
    assert question_payload(rename)["listing"] == ["a -> b"]
    tokens = Decision(
        DecisionKind.PROMPT_TOKENS, "Tokens", context={"tokens": ["prompt_notes"]}
    )
    (field,) = question_payload(tokens)["fields"]
    assert field["name"] == "prompt_notes"
    assert field["required"] is False
    episodes = Decision(
        DecisionKind.EPISODE_MAPPING, "Which?", context={"files": ["a.mkv"]}
    )
    payload = question_payload(episodes)
    assert payload["episodes"] is True
    assert payload["rows"] == [{"value": "a.mkv", "label": "a.mkv"}]


def test_screenshot_links_stay_inside_the_review_folder(tmp_path: Path) -> None:
    (tmp_path / "shots").mkdir()
    image = tmp_path / "shots" / "01 a.png"
    image.write_bytes(b"png")
    page = tmp_path / "review.html"
    pick = Decision(
        DecisionKind.SCREENSHOT_PICK,
        "Pick",
        context={
            "review_page": str(page),
            "candidates": 1,
            "images": [[str(image)]],
            "automatic": [1],
        },
    )
    root = files_of(pick)
    assert root == tmp_path.resolve()
    link = file_link(root, "/api/runs/x/files")
    assert link is not None
    payload = question_payload(pick, link)
    assert payload["images"][0][0]["url"] == "/api/runs/x/files/shots/01%20a.png"
    assert payload["review_page"] == "/api/runs/x/files/review.html"
    assert link(str(tmp_path.parent / "elsewhere.png")) == ""


# --------------------------------------------------------------------------
# over HTTP
# --------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )
    beside = tmp_path / "beside_the_executable"
    beside.mkdir()
    monkeypatch.setattr("nfoforge.config.layout_apply.CURRENT_DIR", beside)
    assert main(["--no-input", "setup", "--no-import"], io.StringIO()) == 0
    return default_paths().user_configs / "config.toml"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    settings = ServerSettings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "x")
    return TestClient(create_app(settings), base_url="http://localhost")


class _FakeWorkflow:
    """Stands in for `Workflow`: asks one question, then reports an upload."""

    seen: dict[str, Any] = {}

    def __init__(self, config: Any, *, sink: Any, ask: Any, stopping: Any) -> None:
        self.sink = sink
        self.ask = ask
        self.seen["stopping"] = stopping

    def _go(self) -> WorkflowResult:
        self.sink.emit(StageStarted("input"))
        self.seen["answer"] = self.ask(CHOICE)
        if self.seen["answer"] is DECLINED:
            return WorkflowResult(JobState.FAILED, Stage.INPUT, error="Declined")
        return WorkflowResult(
            JobState.COMPLETE,
            Stage.PROCESS,
            outcomes={TrackerSelection.AITHER: TrackerRunOutcome.UPLOADED},
        )

    def start(self, request: Any, answers: Any) -> WorkflowResult:
        self.seen.update(request=request, answers=answers)
        return self._go()

    def resume(self, path: Path, answers: Any) -> WorkflowResult:
        self.seen.update(path=path, answers=answers)
        return self._go()


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> type[_FakeWorkflow]:
    _FakeWorkflow.seen = {}
    monkeypatch.setattr("nfoforge.server.routes.runs.Workflow", _FakeWorkflow)
    return _FakeWorkflow


def _waiting(client: TestClient, run_id: str) -> dict[str, Any]:
    body: dict[str, Any] = {}

    def asked() -> bool:
        nonlocal body
        body = client.get(f"/api/runs/{run_id}").json()
        return body["state"] == "waiting"

    _wait(asked)
    return body


def _ended(client: TestClient, run_id: str) -> dict[str, Any]:
    body: dict[str, Any] = {}

    def done() -> bool:
        nonlocal body
        body = client.get(f"/api/runs/{run_id}").json()
        return body["state"] == "ended"

    _wait(done)
    return body


def test_upload_runs_interactively_and_answers_in_the_browser(
    client: TestClient, fake: type[_FakeWorkflow], tmp_path: Path
) -> None:
    release = tmp_path / "Movie.2024.mkv"
    response = client.post(
        "/api/profiles/config/upload",
        json={
            "path": f'"{release}"',
            "trackers": ["AITH"],
            "dry_run": True,
            "release_notes": "New audio.",
        },
    )
    assert response.status_code == 200, response.text
    run_id = response.json()["id"]
    body = _waiting(client, run_id)
    request = fake.seen["request"]
    assert request.path == release
    assert request.mode is AutomationMode.INTERACTIVE
    assert request.trackers == ("AITH",)
    assert request.dry_run is True
    assert request.release_notes == "New audio."
    assert body["question"]["id"] == CHOICE.id

    busy = client.post("/api/profiles/config/upload", json={"path": str(release)})
    assert busy.status_code == 409

    wrong = client.post(
        f"/api/runs/{run_id}/answer", json={"id": CHOICE.id, "value": "9"}
    )
    assert wrong.status_code == 422
    stale = client.post(f"/api/runs/{run_id}/answer", json={"id": "rename", "value": 1})
    assert stale.status_code == 409
    ok = client.post(f"/api/runs/{run_id}/answer", json={"id": CHOICE.id, "value": "2"})
    assert ok.status_code == 200

    outcome = _ended(client, run_id)["outcome"]
    assert fake.seen["answer"] == "2"
    assert outcome["state"] == "complete"
    assert outcome["trackers"] == {"Aither": "uploaded"}
    assert client.get("/api/runs").json()["current"] is None


@pytest.mark.parametrize(
    ("given", "preset", "expected"),
    [
        (None, None, True),
        (False, None, False),
        (None, False, False),
        (True, False, True),
    ],
)
def test_the_page_reviews_unless_told_not_to(
    client: TestClient,
    fake: type[_FakeWorkflow],
    profile: Path,
    given: bool | None,
    preset: bool | None,
    expected: bool,
) -> None:
    body: dict[str, Any] = {"path": "x.mkv", "trackers": ["ATH"], "review": given}
    if preset is not None:
        with profile.open("a", encoding="utf-8") as file:
            file.write(f"\n[presets.auto]\nreview = {str(preset).lower()}\n")
        body["preset"] = "auto"
    response = client.post("/api/profiles/config/upload", json=body)
    assert response.status_code == 200, response.text
    _waiting(client, response.json()["id"])
    assert fake.seen["request"].review is expected


def test_an_unknown_preset_is_refused(
    client: TestClient, fake: type[_FakeWorkflow]
) -> None:
    response = client.post(
        "/api/profiles/config/upload", json={"path": "x.mkv", "preset": "nope"}
    )
    assert response.status_code == 422


def test_stop_ends_the_run_at_its_question(
    client: TestClient, fake: type[_FakeWorkflow]
) -> None:
    run_id = client.post("/api/profiles/config/upload", json={"path": "x.mkv"}).json()[
        "id"
    ]
    _waiting(client, run_id)
    assert client.post(f"/api/runs/{run_id}/stop").status_code == 200
    assert _ended(client, run_id)["outcome"]["state"] == "failed"
    assert fake.seen["answer"] is DECLINED


def test_cancel_ends_the_run(client: TestClient, fake: type[_FakeWorkflow]) -> None:
    run_id = client.post("/api/profiles/config/upload", json={"path": "x.mkv"}).json()[
        "id"
    ]
    _waiting(client, run_id)
    response = client.post(f"/api/runs/{run_id}/cancel")
    assert response.status_code == 200
    assert response.json()["cancelled"] is True
    assert _ended(client, run_id)["outcome"]["state"] == "failed"
    assert client.post("/api/runs/none/cancel").status_code == 404


def test_the_stream_sends_the_run_until_it_ends(
    client: TestClient, fake: type[_FakeWorkflow]
) -> None:
    run_id = client.post("/api/profiles/config/upload", json={"path": "x.mkv"}).json()[
        "id"
    ]
    _waiting(client, run_id)
    client.post(f"/api/runs/{run_id}/answer", json={"id": CHOICE.id, "value": "1"})
    _ended(client, run_id)
    with client.stream("GET", f"/api/runs/{run_id}/stream") as response:
        text = "".join(response.iter_text())
    (line,) = [line for line in text.splitlines() if line.startswith("data: ")]
    view = json.loads(line.removeprefix("data: "))
    assert view["state"] == "ended"
    assert [event["kind"] for event in view["events"]][:2] == [
        "stage_started",
        "question",
    ]


def test_the_server_stops_at_once_with_a_stream_open(
    client: TestClient, fake: type[_FakeWorkflow]
) -> None:
    app: Any = client.app
    server = serve._uvicorn(app, ServerSettings(app.state.settings.data_dir, port=0))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait(lambda: server.started)
    port = server.servers[0].sockets[0].getsockname()[1]
    run_id = client.post("/api/profiles/config/upload", json={"path": "x.mkv"}).json()[
        "id"
    ]
    _waiting(client, run_id)
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET", f"/api/runs/{run_id}/stream")
        response = connection.getresponse()
        assert response.readline().startswith(b"data: ")
        server.should_exit = True
        # it ends as a whole response does; cut off, this raises IncompleteRead
        response.read()
        thread.join(3)  # less than uvicorn waits before it cancels what is left
        assert not thread.is_alive()
    finally:
        connection.close()
        client.post(f"/api/runs/{run_id}/stop")


def test_resume_checks_the_answer_and_carries_the_job_on(
    client: TestClient, fake: type[_FakeWorkflow]
) -> None:
    config = client.app.state.profiles.load("config")  # type: ignore[attr-defined]
    job = build_job(name="Movie", summary=JobSummary(title="Movie"), context={})
    job.state = JobState.WAITING_FOR_INPUT
    job.pending_decision = CHOICE.to_dict()
    job_id = save_job(job, Path(config.settings.general.working_dir)).name
    detail = client.get(f"/api/profiles/config/jobs/{job_id}").json()
    assert detail["pending"]["options"][0]["label"] == "Movie (2024)"
    bad = client.post(
        f"/api/profiles/config/jobs/{job_id}/resume",
        json={"answers": {CHOICE.id: "7"}},
    )
    assert bad.status_code == 422
    good = client.post(
        f"/api/profiles/config/jobs/{job_id}/resume",
        json={"answers": {CHOICE.id: "2"}},
    )
    assert good.status_code == 200
    assert fake.seen["answers"] == {CHOICE.id: "2"}


def test_browse_lists_folders_first(client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "b.mkv").write_bytes(b"12")
    (tmp_path / "a folder").mkdir()
    (tmp_path / ".hidden").mkdir()
    body = client.get("/api/browse", params={"path": str(tmp_path)}).json()
    names = [entry["name"] for entry in body["entries"]]
    assert names.index("a folder") < names.index("b.mkv")
    assert ".hidden" not in names
    file = next(entry for entry in body["entries"] if entry["name"] == "b.mkv")
    assert file["size"] == 2
    assert file["modified"] == (tmp_path / "b.mkv").stat().st_mtime
    assert body["parent"] == str(tmp_path.resolve().parent)
    from_file = client.get("/api/browse", params={"path": str(tmp_path / "b.mkv")})
    assert from_file.json()["path"] == str(tmp_path.resolve())
    assert (
        client.get("/api/browse", params={"path": str(tmp_path / "no")}).status_code
        == 404
    )
    assert client.get("/api/browse").json()["entries"]


def test_only_the_statistics_of_a_log_are_given(
    client: TestClient, tmp_path: Path
) -> None:
    log = tmp_path / "x.log"
    log.write_text("secret\nx264 [info]: frame I:2\nencoded 9 frames\n", "utf-8")
    good = client.get("/api/encode-log", params={"path": f'"{log}"'})
    assert good.json() == {"log": "x264 [info]: frame I:2\nencoded 9 frames"}
    log.write_text("secret", encoding="utf-8")
    for path in (str(log), str(tmp_path / "no"), " "):
        bad = client.get("/api/encode-log", params={"path": path})
        assert bad.status_code == 422
        assert "secret" not in bad.json()["detail"]


def test_folders_are_remembered_and_pinned(client: TestClient, tmp_path: Path) -> None:
    for number in range(12):
        folder = tmp_path / f"f{number}"
        folder.mkdir()
        client.post("/api/folders/recent", json={"path": str(folder)})
    client.post("/api/folders/recent", json={"path": str(tmp_path / "f5")})
    recent = client.get("/api/folders").json()["recent"]
    assert recent[:2] == [str(tmp_path / "f5"), str(tmp_path / "f11")]
    assert len(recent) == len(set(recent)) == 10

    pin = {"path": str(tmp_path / "f1"), "pinned": True}
    client.put("/api/folders/pinned", json=pin)
    assert client.put("/api/folders/pinned", json=pin).json()["pinned"] == [pin["path"]]
    gone = {"path": str(tmp_path / "no"), "pinned": True}
    assert client.put("/api/folders/pinned", json=gone).status_code == 404
    (tmp_path / "f1").rmdir()
    unpin = {**pin, "pinned": False}
    assert client.put("/api/folders/pinned", json=unpin).json()["pinned"] == []

    (tmp_path / "data" / "folders.json").write_text("[broken", encoding="utf-8")
    assert client.get("/api/folders").json() == {"recent": [], "pinned": []}


def test_known_releases_are_those_in_the_folder(
    client: TestClient, tmp_path: Path
) -> None:
    config = client.app.state.profiles.load("config")  # type: ignore[attr-defined]
    media = tmp_path / "media"
    (media / "sub").mkdir(parents=True)
    for path in (media / "a.mkv", media / "b.mkv", media / "sub" / "b.mkv"):
        path.write_bytes(b"1")
    for path in (media / "a.mkv", media / "sub" / "b.mkv", media / "gone.mkv"):
        job = build_job(name="x", summary=JobSummary(input_path=str(path)), context={})
        job.state = JobState.COMPLETE
        save_job(job, Path(config.settings.general.working_dir))
    known = client.get(
        "/api/profiles/config/known-releases", params={"path": str(media)}
    ).json()
    assert known == {str(media / "a.mkv"): "complete"}
