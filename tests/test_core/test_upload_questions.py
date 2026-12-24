"""The questions raised while an upload is under way."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import pytest

from nfoforge.backend.jobs import load_job
from nfoforge.backend.upload_retry import (
    ImageRetryAction,
    ImageUploadFailure,
    TrackerRunOutcome,
    TrumpOffer,
    UploadFailure,
    UploadFailurePhase,
    UploadRetryAction,
)
from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.answers import check_answer, secret_fields
from nfoforge.core.workflow.decisions import (
    DECLINED,
    Answered,
    Decision,
    InteractivePolicy,
    require,
)
from nfoforge.core.workflow.engine import Workflow
from nfoforge.core.workflow.events import CollectingSink
from nfoforge.core.workflow.retry import (
    LiveQuestions,
    image_retry_answer,
    image_retry_decision,
    trump_decision,
    trump_reason_decision,
    two_factor_decision,
    upload_retry_decision,
)
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.image_host import ImageHost
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import ProcessCancelled
from nfoforge.packages.custom_types import ImageHostRef
from nfoforge.server.questions import question_payload
from tests.test_core.test_workflow_engine import (
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    config,
    movie,
)

__all__ = ["config", "movie"]  # fixtures

AITHER = TrackerSelection.AITHER
IMGBB = ImageHostRef(ImageHost.IMAGE_BB)
PIXHOST = ImageHostRef(ImageHost.PIXHOST)


def _failure(**kwargs: Any) -> UploadFailure:
    base: dict[str, Any] = {
        "tracker": AITHER,
        "phase": UploadFailurePhase.UPLOAD,
        "message": "connection refused",
        "attempt": 3,
        "automatic_attempts": 3,
        "retryable": True,
    }
    return UploadFailure(**(base | kwargs))


def _image_failure(**kwargs: Any) -> ImageUploadFailure:
    base: dict[str, Any] = {
        "host": IMGBB,
        "trackers": (AITHER,),
        "failed_positions": (1, 4),
        "total": 6,
        "attempt": 1,
        "automatic_attempts": 3,
        "timeout": 60,
        "message": "2 of 6 image uploads failed",
    }
    return ImageUploadFailure(**(base | kwargs))


# --------------------------------------------------------------------------
# the questions
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("failure", "default"),
    [
        (_failure(), "retry"),
        (_failure(retryable=False), "skip"),
        (_failure(server_accepted=True), "skip"),
        (_failure(phase=UploadFailurePhase.HEALTH_CHECK, retryable=False), "retry"),
        (_failure(phase=UploadFailurePhase.INJECTION), "retry"),
        (_failure(phase=UploadFailurePhase.DOWNLOAD, server_accepted=True), "skip"),
    ],
)
def test_only_a_retry_that_cannot_duplicate_is_preselected(
    failure: UploadFailure, default: str
) -> None:
    assert upload_retry_decision(failure, 1).default == default


def test_a_retry_that_may_duplicate_says_so() -> None:
    decision = upload_retry_decision(_failure(server_accepted=True), 1)

    assert "may already have the release" in decision.prompt
    assert "duplicate" in decision.context["labels"]["retry"]


def test_an_accepted_upload_is_never_offered_again() -> None:
    decision = upload_retry_decision(
        _failure(phase=UploadFailurePhase.DOWNLOAD, server_accepted=True), 1
    )

    assert decision.options == ("skip", "stop")


def test_a_failed_image_host_offers_a_longer_wait_and_the_other_hosts() -> None:
    failure, hosts = _image_failure(), [IMGBB, PIXHOST]
    decision = image_retry_decision(failure, hosts, 1)

    assert decision.options == ("retry", "wait", "host:PIXHOST", "stop")
    waited = image_retry_answer("wait", failure, hosts)
    assert (waited.action, waited.timeout) == (ImageRetryAction.RETRY, 180)
    moved = image_retry_answer("host:PIXHOST", failure, hosts)
    assert (moved.action, moved.host) == (ImageRetryAction.SWITCH_HOST, PIXHOST)
    assert image_retry_answer("stop", failure, hosts).action is ImageRetryAction.CANCEL


def test_no_longer_wait_is_offered_past_the_limit() -> None:
    decision = image_retry_decision(_image_failure(timeout=600), [], 1)

    assert decision.options == ("retry", "stop")


def test_the_page_gets_the_choices_in_words() -> None:
    payload = question_payload(upload_retry_decision(_failure(), 1))

    assert payload["shape"] == "choice"
    assert payload["default"] == "retry"
    assert payload["options"][0] == {"value": "retry", "label": "Try again"}


def test_a_two_factor_code_is_secret_and_may_be_left_empty() -> None:
    decision = two_factor_decision(TrackerSelection.PASS_THE_POPCORN, 1)

    assert secret_fields(decision) == {"code"}
    assert check_answer(decision, {}) == {}
    assert check_answer(decision, {"code": "012345"}) == {"code": "012345"}


def test_a_code_reaches_the_tracker_and_declining_gives_up() -> None:
    given: list[Any] = [{"code": " 012345 "}, {}, DECLINED]
    policy = InteractivePolicy(lambda _decision: given.pop(0))
    live = LiveQuestions(lambda decision: require(policy, decision), lambda: [])

    assert [live.two_factor() for _ in range(3)] == ["012345", None, None]


OFFER = TrumpOffer(
    TrackerSelection.ANTHELION, "The slot is filled.", "1080p Encode", "https://x/9"
)


def test_a_trump_is_not_the_default_and_its_reason_is_optional() -> None:
    decision = trump_decision(OFFER, 1)
    assert decision.default == "skip"
    assert "https://x/9" in decision.prompt
    reason = trump_reason_decision(OFFER, 1)
    assert "1080p Encode" in reason.prompt
    assert reason.id != decision.id
    assert check_answer(reason, {}) == {}


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (["trump", {"reason": " grain "}], "grain"),
        (["trump", {}], ""),
        (["skip"], None),
        ([DECLINED], None),
        (["trump", DECLINED], None),
    ],
)
def test_only_a_confirmed_trump_is_one(given: list[Any], expected: str | None) -> None:
    policy = InteractivePolicy(lambda _decision: given.pop(0))
    live = LiveQuestions(lambda decision: require(policy, decision), lambda: [])
    assert live.trump(OFFER) == expected
    assert given == []


def test_a_trump_is_never_confirmed_in_advance() -> None:
    decision = trump_decision(OFFER, 1)
    policy = InteractivePolicy(lambda _d: "skip", {decision.id: "trump"})
    assert policy.resolve(decision) == Answered("skip")


def test_an_answer_given_in_advance_never_settles_a_failure() -> None:
    decision = upload_retry_decision(_failure(server_accepted=True), 1)
    policy = InteractivePolicy(lambda _d: "skip", {decision.id: "retry"})

    assert policy.resolve(decision) == Answered("skip")


# --------------------------------------------------------------------------
# in a run
# --------------------------------------------------------------------------
class FailingProcess(FakeProcess):
    """Each tracker fails until it is skipped or the run is stopped, or until
    `failures` have been reported."""

    def __init__(self, failures: int = 99, **failure: Any) -> None:
        super().__init__()
        self.failures = failures
        self.failure = failure
        self.asks_for_codes = False

    def process_trackers(self, **kwargs: Any) -> None:
        ask = kwargs["upload_retry_cb"]
        self.asks_for_codes = cast(Any, self).prompt_2fa is not None
        assert self.asks_for_codes == (cast(Any, self).confirm_trump is not None)
        assert (ask is None) == (kwargs["image_retry_cb"] is None)
        failed = (
            TrackerRunOutcome.MAY_HAVE_UPLOADED
            if self.failure.get("server_accepted")
            else TrackerRunOutcome.UPLOAD_FAILED
        )
        for name in kwargs["process_dict"]:
            tracker = TrackerSelection(name)
            outcome = TrackerRunOutcome.UPLOADED
            while self.failures:
                self.failures -= 1
                outcome = failed
                if ask is None:
                    break
                action = ask(_failure(tracker=tracker, **self.failure))
                if action is UploadRetryAction.CANCEL:
                    kwargs["run_outcome_cb"](tracker, outcome)
                    raise ProcessCancelled
                if action is UploadRetryAction.SKIP:
                    break
                outcome = TrackerRunOutcome.UPLOADED
            kwargs["run_outcome_cb"](tracker, outcome)


def _run(
    config: ConfigManager,
    movie: Path,
    process: FailingProcess,
    answers: Sequence[Any] = (),
    mode: AutomationMode = AutomationMode.INTERACTIVE,
) -> tuple[Any, list[Decision]]:
    asked: list[Decision] = []
    replies = list(answers)

    def ask(decision: Decision) -> Any:
        asked.append(decision)
        return replies.pop(0)

    workflow = Workflow(
        config,
        sink=CollectingSink(),
        ask=ask,
        process_backend=cast(Any, process),
        search_backend=cast(Any, FakeSearch({"42": _row("42")})),
    )
    return workflow.start(_request(movie, mode=mode)), asked


def test_a_failed_upload_is_tried_again_when_asked(
    config: ConfigManager, movie: Path
) -> None:
    process = FailingProcess(failures=2)
    result, asked = _run(config, movie, process, ["retry", "retry"])

    assert result.state is JobState.COMPLETE, result.error
    assert result.outcomes == {AITHER: TrackerRunOutcome.UPLOADED}
    # numbered, so a late answer to the first cannot settle the second
    assert [decision.id for decision in asked] == [
        "upload_retry:AITHER:1",
        "upload_retry:AITHER:2",
    ]
    assert process.asks_for_codes
    assert load_job(result.job_path).decision_answers == {}


@pytest.mark.parametrize("answer", ["stop", DECLINED])
def test_stopping_keeps_a_job_that_can_be_resumed(
    config: ConfigManager, movie: Path, answer: Any
) -> None:
    result, _asked = _run(config, movie, FailingProcess(), [answer])

    assert result.state is JobState.FAILED
    assert "Stopped when asked" in result.error
    assert "connection refused" in result.error
    job = load_job(result.job_path)
    assert not job.archived
    assert job.decision_answers == {}


def test_stopping_where_the_release_may_have_landed_archives_it(
    config: ConfigManager, movie: Path
) -> None:
    process = FailingProcess(server_accepted=True)
    result, _asked = _run(config, movie, process, ["stop"])

    assert result.state is JobState.FAILED
    assert load_job(result.job_path).archived


@pytest.mark.parametrize("mode", [AutomationMode.SAFE, AutomationMode.UNATTENDED])
def test_a_run_nobody_follows_is_not_asked(
    config: ConfigManager, movie: Path, mode: AutomationMode
) -> None:
    process = FailingProcess()
    result, asked = _run(config, movie, process, mode=mode)

    assert not asked
    assert not process.asks_for_codes
    assert result.outcomes == {AITHER: TrackerRunOutcome.UPLOAD_FAILED}
