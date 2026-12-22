"""The review before an upload: its question, its answer, and a run through it."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from nfoforge.backend.jobs import load_job
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.answers import AnswerError, check_answer
from nfoforge.core.workflow.decisions import Decision
from nfoforge.core.workflow.engine import Workflow
from nfoforge.core.workflow.events import CollectingSink
from nfoforge.core.workflow.review import overview_decision, review_text
from nfoforge.core.workflow.upload import DupeCheckResult
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.server.questions import files_of, question_payload
from tests.test_core.test_workflow_engine import (
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    config,
    movie,
)

__all__ = ["config", "movie"]  # fixtures

AITHER, HUNO = TrackerSelection.AITHER, TrackerSelection.HUNO


def _decision(screenshots: tuple[Path, ...] = ()) -> Decision:
    return overview_decision(
        {
            AITHER: {"title": "The Movie 2024", "nfo": "line one\nline two"},
            HUNO: {"title": "The Movie (2024)", "nfo": "huno"},
        },
        dupes=DupeCheckResult(
            found=[str(HUNO)],
            matches={str(HUNO): [SimpleNamespace(name="Other", url="https://x/1")]},
        ),
        images={},
        hosts={},
        screenshots=screenshots,
    )


# --------------------------------------------------------------------------
# the question and its answer
# --------------------------------------------------------------------------
def test_yes_leaves_out_a_tracker_with_a_possible_dupe() -> None:
    assert check_answer(_decision(), "yes") == {"trackers": ["AITHER"], "nfos": {}}


@pytest.mark.parametrize("given", ["huno, aither", ["HUNO", str(AITHER)]])
def test_named_trackers_go_ahead_dupe_or_not(given: Any) -> None:
    assert check_answer(_decision(), given)["trackers"] == ["HUNO", "AITHER"]


def test_only_a_changed_nfo_counts_as_an_edit() -> None:
    answer = check_answer(
        _decision(),
        {"trackers": ["AITHER"], "nfos": {"AITHER": "line one\r\nline two"}},
    )
    assert answer["nfos"] == {}
    answer = check_answer(_decision(), {"nfos": {"AITHER": "mine"}})
    assert answer == {"trackers": ["AITHER"], "nfos": {"AITHER": "mine"}}
    # what is saved with a job is checked again on resume
    assert check_answer(_decision(), answer) == answer


@pytest.mark.parametrize(
    "given",
    ["no", [], "", "nope", {"tracker": ["AITHER"]}, {"nfos": {"LST": "x"}}],
)
def test_an_answer_that_uploads_nothing_or_elsewhere_is_refused(given: Any) -> None:
    with pytest.raises(AnswerError):
        check_answer(_decision(), given)


def test_the_page_and_the_terminal_get_everything(tmp_path: Path) -> None:
    decision = _decision((tmp_path / "1.png", tmp_path / "2.png"))
    payload = question_payload(decision, lambda path: f"/f/{Path(path).name}")

    assert payload["shape"] == "review"
    assert [shot["url"] for shot in payload["screenshots"]] == ["/f/1.png", "/f/2.png"]
    assert payload["trackers"][1]["dupes"] == [{"name": "Other", "url": "https://x/1"}]
    assert files_of(decision) == tmp_path.resolve()
    assert files_of(_decision()) is None
    text = review_text(decision)
    for shown in ("The Movie 2024", "line two", "May already have", "https://x/1"):
        assert shown in text


# --------------------------------------------------------------------------
# in a run
# --------------------------------------------------------------------------
class ReviewedProcess(FakeProcess):
    def __init__(self, dupes: tuple[str, ...] = (), fails: bool = False) -> None:
        super().__init__(dupes)
        self.template_selector_be = SimpleNamespace(load_templates=lambda: None)
        self.fails = fails
        self.edits: dict[TrackerSelection, str] = {}

    def stand_in_images(self, *_args: object) -> dict[Any, Any]:
        return {}

    def graphs_wanted(self, *_args: object) -> tuple[dict[Any, Any], list[Any]]:
        return {}, []

    def make_graphs(self, *_args: object) -> tuple[dict[Any, Any], list[str]]:
        return {}, []

    def stand_in_graphs(self, *_args: object) -> dict[Any, Any]:
        return {}

    def render_release_data(
        self, _context: object, trackers: list[TrackerSelection], *_args: object
    ) -> dict[TrackerSelection, dict[str, str | None]]:
        return {tracker: {"title": "T", "nfo": "made"} for tracker in trackers}

    def process_trackers(self, **kwargs: Any) -> None:
        self.edits = kwargs["nfo_edits"]
        if self.fails:
            raise RuntimeError("image host down")
        super().process_trackers(**kwargs)


def _workflow(
    config: ConfigManager, process: FakeProcess, answers: list[Any]
) -> tuple[Workflow, list[Decision]]:
    asked: list[Decision] = []

    def ask(decision: Decision) -> Any:
        asked.append(decision)
        return answers.pop(0)

    workflow = Workflow(
        config,
        sink=CollectingSink(),
        ask=ask,
        process_backend=cast(Any, process),
        search_backend=cast(Any, FakeSearch({"42": _row("42")})),
    )
    return workflow, asked


def _reviewed(movie: Path, **kwargs: Any) -> Any:
    base = {"mode": AutomationMode.INTERACTIVE, "review": True}
    return _request(movie, **(base | kwargs))


def test_a_review_sends_only_what_was_ticked_with_its_edits(
    config: ConfigManager, movie: Path
) -> None:
    process = ReviewedProcess()
    workflow, asked = _workflow(
        config, process, [{"trackers": ["AITHER"], "nfos": {"AITHER": "mine"}}]
    )

    result = workflow.start(_reviewed(movie, trackers=("aither", "huno")))

    assert result.state is JobState.COMPLETE, result.error
    assert [decision.id for decision in asked] == ["overview"]
    assert process.uploaded == [str(AITHER)]
    assert process.edits == {AITHER: "mine"}
    assert result.outcomes[HUNO] is TrackerRunOutcome.SKIPPED


def test_a_review_shows_dupes_instead_of_asking_about_each(
    config: ConfigManager, movie: Path
) -> None:
    process = ReviewedProcess(dupes=("Other.Release",))
    workflow, asked = _workflow(config, process, [["AITHER"]])

    result = workflow.start(_reviewed(movie))

    assert [decision.id for decision in asked] == ["overview"]
    assert asked[0].context["trackers"][0]["selected"] is False
    assert result.outcomes == {AITHER: TrackerRunOutcome.UPLOADED}


def test_a_failed_run_is_reviewed_again_with_its_edits(
    config: ConfigManager, movie: Path
) -> None:
    process = ReviewedProcess(fails=True)
    workflow, asked = _workflow(config, process, [{"nfos": {"AITHER": "mine"}}, "yes"])
    failed = workflow.start(_reviewed(movie))
    assert failed.state is JobState.FAILED
    assert failed.job_path is not None

    process.fails = False
    done = workflow.resume(failed.job_path)

    assert done.state is JobState.COMPLETE, done.error
    assert len(asked) == 2
    assert asked[1].context["trackers"][0]["nfo"] == "mine"
    assert process.edits == {AITHER: "mine"}


def test_safe_mode_saves_the_review_and_uploads_on_its_answer(
    config: ConfigManager, movie: Path
) -> None:
    process = ReviewedProcess()
    workflow, asked = _workflow(config, process, [])
    waiting = workflow.start(_reviewed(movie, mode=AutomationMode.SAFE))

    assert waiting.state is JobState.WAITING_FOR_INPUT
    assert waiting.job_path is not None
    assert not process.uploaded
    pending = Decision.from_dict(load_job(waiting.job_path).pending_decision or {})
    assert pending.context["trackers"][0]["nfo"] == "made"

    done = workflow.resume(waiting.job_path, {"overview": True})

    assert done.state is JobState.COMPLETE, done.error
    assert not asked
    assert process.uploaded == [str(AITHER)]


def test_an_unattended_review_needs_its_answer_up_front(
    config: ConfigManager, movie: Path
) -> None:
    process = ReviewedProcess()
    workflow, _asked = _workflow(config, process, [])
    request = _reviewed(movie, mode=AutomationMode.UNATTENDED)

    assert "--review" in (workflow.start(request).error or "")
    assert workflow.start(request, {"overview": "yes"}).state is JobState.COMPLETE
