"""What an upload says of itself, over what the profile says."""

from typing import Any

import pytest

from nfoforge.config.config import ConfigManager
from nfoforge.core.trackers.options import (
    UPLOAD_OPTIONS,
    upload_options,
    with_options,
)
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.enums.trackers.beyondhd import BHDLiveRelease, BHDPromo
from nfoforge.utils.secret_redaction import CREDENTIAL_FIELD_NAMES
from tests.test_core.test_workflow_engine import config

__all__ = ["config"]  # the fixture

BHD = TrackerSelection.BEYOND_HD


def test_the_options_are_put_over_a_copy(config: ConfigManager) -> None:
    trackers = config.settings.trackers
    before = trackers.beyond_hd
    changed = with_options(
        trackers,
        {
            "BEYOND_HD": {
                "promo": "PROMO_50",
                "live_release": "DRAFT",
                "anonymous": True,
            },
            "LST": {"free": 25},
        },
    )
    assert changed.beyond_hd.promo is BHDPromo.PROMO_50
    assert changed.beyond_hd.live_release is BHDLiveRelease.DRAFT
    assert changed.beyond_hd.anonymous
    assert changed.lst.free == 25
    assert changed.aither is trackers.aither
    assert trackers.beyond_hd is before
    assert before.promo is BHDPromo.NO_PROMO
    assert before.live_release is BHDLiveRelease.LIVE
    assert with_options(trackers, {}) is trackers


@pytest.mark.parametrize(
    "given",
    [
        {"NOPE": {"promo": "PROMO_50"}},
        {"BEYOND_HD": {"promo": "PROMO_99"}},
        {"BEYOND_HD": {"promo": True}},
        {"BEYOND_HD": {"anonymous": 1}},
        {"BEYOND_HD": {"api_key": "stolen"}},
        {"BEYOND_HD": {"sticky": True}},
        {"LST": {"free": 101}},
        {"LST": {"free": True}},
    ],
)
def test_what_does_not_fit_is_refused(
    config: ConfigManager, given: dict[str, dict[str, Any]]
) -> None:
    with pytest.raises(ValueError):
        with_options(config.settings.trackers, given)


def test_every_tracker_takes_the_options_it_lists(config: ConfigManager) -> None:
    assert not set(UPLOAD_OPTIONS) & CREDENTIAL_FIELD_NAMES
    trackers = config.settings.trackers
    for tracker, info in trackers.by_selection().items():
        listed = upload_options(tracker, info)
        given = {option["key"]: option["value"] for option in listed}
        assert with_options(trackers, {tracker.name: given}) == trackers


def test_a_choice_is_listed_with_its_labels(config: ConfigManager) -> None:
    listed = upload_options(BHD, config.settings.trackers.beyond_hd)
    assert [option["key"] for option in listed][:2] == ["live_release", "promo"]
    assert listed[0]["value"] == "LIVE"
    assert listed[0]["choices"] == [
        {"value": "DRAFT", "label": "Draft"},
        {"value": "LIVE", "label": "Live"},
    ]
