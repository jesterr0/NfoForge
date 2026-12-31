from unittest.mock import MagicMock, patch

import pytest

from nfoforge.backend.trackers.blutopia import BlutopiaSearch
from nfoforge.backend.trackers.passthepopcorn import PTPSearch
from nfoforge.backend.trackers.unit3d_base import Unit3dBaseSearch
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import TrackerError


@pytest.mark.parametrize("status_code", [401, 403, 500])
@patch("niquests.Session.get")
def test_ptp_search_reports_http_failures(get: MagicMock, status_code: int) -> None:
    response = MagicMock(status_code=status_code, reason="failure")
    get.return_value = response
    search = PTPSearch("api-user", "api-key")

    with pytest.raises(TrackerError, match=f"HTTP {status_code}"):
        search.search("Example", 2026, "Example.2026.mkv")


@pytest.mark.parametrize("status_code", [401, 403, 500])
@patch("niquests.Session.get")
def test_unit3d_search_reports_http_failures(get: MagicMock, status_code: int) -> None:
    response = MagicMock(status_code=status_code, reason="failure")
    get.return_value.__enter__.return_value = response
    search = Unit3dBaseSearch(
        TrackerSelection.AITHER,
        TrackerSelection.AITHER.get_root_url(),
        "api-key",
    )

    with pytest.raises(TrackerError, match=f"HTTP {status_code}"):
        search.search("Example.2026.mkv")


@patch("niquests.Session.get")
def test_unit3d_search_sends_the_key_as_a_bearer_token(get: MagicMock) -> None:
    """Blutopia answers HTTP 400 to a key in the `api_token` query parameter."""
    response = MagicMock(status_code=200)
    response.json.return_value = {"data": []}
    get.return_value.__enter__.return_value = response

    assert BlutopiaSearch(" api-key\n").search("Example.2026.mkv") == []

    request = get.call_args.kwargs
    assert request["headers"]["Authorization"] == "Bearer api-key"
    assert request["headers"]["Accept"] == "application/json"
    assert request["params"] == {"file_name": "Example.2026.mkv", "perPage": "50"}
