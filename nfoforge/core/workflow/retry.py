"""The questions an upload raises once it is under way.

An upload that fails, images that do not reach their host, a tracker that wants
a two-factor code and a slot that is already taken all need somebody there at that moment. `LiveQuestions`
puts them to the person following an interactive run, as the callbacks
`ProcessBackEnd` takes, and turns the answers back into what it expects. Runs
with nobody there do not use it: the backend then fails the tracker or the run
after its automatic retries.

These questions are never answered in advance and never saved with the job
(`decisions.LIVE_KINDS`): "retry" given once would otherwise answer every later
failure too. Each is numbered, so an answer can only settle the failure it was
given for.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from nfoforge.backend.upload_retry import (
    ImageRetryAction,
    ImageRetryDecision,
    ImageUploadFailure,
    TrumpOffer,
    UploadFailure,
    UploadFailurePhase,
    UploadRetryAction,
)
from nfoforge.core.workflow.answers import Field, FieldKind
from nfoforge.core.workflow.decisions import (
    Decision,
    DecisionKind,
    DecisionShape,
    DecisionStop,
)
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.packages.custom_types import ImageHostRef

RETRY = "retry"
WAIT = "wait"
SKIP = "skip"
STOP = "stop"
TRUMP = "trump"
_HOST = "host:"

_LONGER = 3
"""How many times the timeout "wait longer" allows."""
_MAX_TIMEOUT = 600
"""Seconds."""


def upload_retry_decision(failure: UploadFailure, number: int) -> Decision:
    """What to do about a tracker whose upload, or its client, failed."""
    tracker = str(failure.tracker)
    options = [RETRY, SKIP, STOP]
    labels = {
        RETRY: "Try again",
        SKIP: "Skip this tracker and go on",
        STOP: "Stop, and leave the remaining trackers",
    }
    # Only a retry that cannot create a second upload is pre-selected.
    default = RETRY
    if failure.phase is UploadFailurePhase.DOWNLOAD:
        what = "The release was uploaded, but its torrent could not be downloaded from"
        note = (
            "The torrent made here was kept. Uploading again would create a duplicate."
        )
        options.remove(RETRY)
        del labels[RETRY]
        labels[SKIP] = "Keep the upload and go on"
        default = SKIP
    elif failure.phase is UploadFailurePhase.INJECTION:
        what = "The torrent could not be added to the torrent client for"
        note = "The release is already uploaded, so trying again is safe."
        labels[RETRY] = "Try adding it again"
        labels[SKIP] = "Go on without adding it"
    elif failure.server_accepted:
        what = "The upload failed for"
        note = (
            "The tracker may already have the release. Check there before "
            "uploading again: it could create a duplicate."
        )
        labels[RETRY] = "Upload again (may create a duplicate)"
        default = SKIP
    elif failure.phase is UploadFailurePhase.HEALTH_CHECK:
        what = "Nothing was uploaded, as there was no answer from"
        note = ""
    else:
        what = "The upload failed for"
        note = ""
        if not failure.retryable:
            note = (
                "This does not look like a passing problem. Check the tracker "
                "and its settings before trying again."
            )
            default = SKIP
    prompt = f"{what} {tracker}: {failure.message}"
    return Decision(
        DecisionKind.UPLOAD_RETRY,
        f"{prompt}\n{note}" if note else prompt,
        subject=f"{failure.tracker.name}:{number}",
        options=tuple(options),
        default=default,
        context={"labels": labels},
    )


def _longer_timeout(timeout: int) -> int:
    return max(timeout, min(timeout * _LONGER, _MAX_TIMEOUT))


def image_retry_decision(
    failure: ImageUploadFailure, hosts: Sequence[ImageHostRef], number: int
) -> Decision:
    """What to do about screenshots an image host did not take."""
    failed = len(failure.failed_positions)
    labels = {RETRY: f"Send the {failed} missing again"}
    longer = _longer_timeout(failure.timeout)
    if longer > failure.timeout:
        labels[WAIT] = f"Send them again, waiting up to {longer} seconds for the host"
    for host in hosts:
        if host != failure.host:
            labels[_HOST + host.key()] = f"Send all {failure.total} to {host} instead"
    labels[STOP] = "Stop before anything is uploaded to a tracker"
    prompt = f"{failed} of {failure.total} screenshots did not reach {failure.host}."
    if failure.trackers:
        prompt += f" Waiting on them: {', '.join(map(str, failure.trackers))}."
    return Decision(
        DecisionKind.IMAGE_RETRY,
        prompt,
        subject=f"{failure.host.key()}:{number}",
        options=tuple(labels),
        default=RETRY,
        context={"labels": labels},
    )


def image_retry_answer(
    answer: str, failure: ImageUploadFailure, hosts: Sequence[ImageHostRef]
) -> ImageRetryDecision:
    """An `image_retry_decision` answer, as the backend takes it."""
    if answer == RETRY:
        return ImageRetryDecision(ImageRetryAction.RETRY)
    if answer == WAIT:
        return ImageRetryDecision(
            ImageRetryAction.RETRY, timeout=_longer_timeout(failure.timeout)
        )
    for host in hosts:
        if answer == _HOST + host.key():
            return ImageRetryDecision(ImageRetryAction.SWITCH_HOST, host=host)
    return ImageRetryDecision(ImageRetryAction.CANCEL)


def two_factor_decision(tracker: TrackerSelection, number: int) -> Decision:
    prompt = f"{tracker} wants a two-factor code to log in. Leave it empty to give up."
    if number > 1:
        prompt += " If you gave one just now, it was not accepted."
    return Decision(
        DecisionKind.TWO_FACTOR,
        prompt,
        subject=f"{tracker.name}:{number}",
        context={
            "fields": [
                Field("code", "Code", FieldKind.SECRET, required=False).to_dict()
            ]
        },
    )


def trump_decision(offer: TrumpOffer, number: int) -> Decision:
    lines = [f"{offer.tracker}: {offer.message}"]
    if offer.url:
        lines.append(f"It has: {offer.url}")
    lines.append("Compare the two first. The staff do too, after an upload as a trump.")
    return Decision(
        DecisionKind.TRUMP,
        "\n".join(lines),
        subject=f"{offer.tracker.name}:{number}",
        options=(TRUMP, SKIP),
        default=SKIP,
        context={
            "labels": {
                TRUMP: "Mine is a trump of it: upload it",
                SKIP: "It is not: do not upload it",
            }
        },
    )


def trump_reason_decision(offer: TrumpOffer, number: int) -> Decision:
    slot = f" in the {offer.slot} slot" if offer.slot else ""
    return Decision(
        DecisionKind.TRUMP,
        f"Why is yours better than the one{slot}? The staff of {offer.tracker} "
        "read this. It may be left empty.",
        subject=f"{offer.tracker.name}:{number}:reason",
        shape=DecisionShape.FIELDS,
        context={"fields": [Field("reason", "Reason", required=False).to_dict()]},
    )


class LiveQuestions:
    """`ProcessBackEnd`'s callbacks, put to a person through `decide`.

    Declining a question stops the upload there. It is never raised through
    the backend, which would take it for an upload whose fate is unknown.
    """

    def __init__(
        self,
        decide: Callable[[Decision], Any],
        image_hosts: Callable[[], Sequence[ImageHostRef]],
    ) -> None:
        self._decide = decide
        self._image_hosts = image_hosts
        self._asked = 0
        self._codes = 0
        self._trumps = 0
        self.stopped_at = ""
        """The failure the person stopped the upload at, if they did."""

    def upload_retry(self, failure: UploadFailure) -> UploadRetryAction:
        self._asked += 1
        try:
            answer = self._decide(upload_retry_decision(failure, self._asked))
        except DecisionStop:
            answer = STOP
        if answer == RETRY:
            return UploadRetryAction.RETRY
        if answer == SKIP:
            return UploadRetryAction.SKIP
        self.stopped_at = f"{failure.tracker} failed ({failure.message})"
        return UploadRetryAction.CANCEL

    def image_retry(self, failure: ImageUploadFailure) -> ImageRetryDecision:
        self._asked += 1
        hosts = self._image_hosts()
        try:
            answer = self._decide(image_retry_decision(failure, hosts, self._asked))
        except DecisionStop:
            answer = STOP
        decision = image_retry_answer(answer, failure, hosts)
        if decision.action is ImageRetryAction.CANCEL:
            self.stopped_at = f"screenshots did not reach {failure.host}"
        return decision

    def two_factor(self) -> str | None:
        """A code for PassThePopcorn, the one tracker that asks. None gives up,
        which fails that tracker's upload, and that is asked about in turn."""
        self._codes += 1
        try:
            answer = self._decide(
                two_factor_decision(TrackerSelection.PASS_THE_POPCORN, self._codes)
            )
        except DecisionStop:
            return None
        return str(answer.get("code") or "").strip() or None

    def trump(self, offer: TrumpOffer) -> str | None:
        """The reason for a trump, or None when it is not one. Turning either
        question away is a no."""
        self._trumps += 1
        try:
            if self._decide(trump_decision(offer, self._trumps)) != TRUMP:
                return None
            answer = self._decide(trump_reason_decision(offer, self._trumps))
        except DecisionStop:
            return None
        return str(answer.get("reason") or "").strip()
