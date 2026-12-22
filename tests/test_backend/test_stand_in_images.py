"""Stand-in links for screenshots that are not uploaded yet."""

from pathlib import Path
from typing import Any, cast

import pytest

from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.utils.stand_in_images import fill_stand_ins, stand_in_image
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.image_host import ImageHost, ImageSource
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.enums.upload_process import RunPhase
from nfoforge.exceptions import ProcessError
from nfoforge.packages.custom_types import (
    DISABLED_HOST,
    ImageHostRef,
    ImageUploadData,
    ImageUploadFromTo,
)
from tests.test_backend.test_prepared_jobs import (
    _backend,
    _context,
    _kwargs,
    _record_titles,
    _stub_torrent_writes,
    generating,
)

__all__ = ["_stub_torrent_writes", "generating"]  # fixtures

AITHER = TrackerSelection.AITHER
REAL = {
    0: ImageUploadData("https://host/a.png", "https://host/a.md.png"),
    1: ImageUploadData("https://host/b.png", None),
}


def test_each_stand_in_becomes_its_own_image() -> None:
    first, second = stand_in_image(0), stand_in_image(1)
    text = (
        f"[url={first.url}][img=350]{first.medium_url}[/img][/url] {second.medium_url}"
    )

    assert fill_stand_ins(text, REAL) == (
        "[url=https://host/a.png][img=350]https://host/a.md.png[/img][/url] "
        "https://host/b.png"
    )


@pytest.mark.parametrize(
    "text", [stand_in_image(7).url, "https://nfoforge.invalid/oops"]
)
def test_a_stand_in_left_over_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="placeholder"):
        fill_stand_ins(text, REAL)


@pytest.mark.parametrize("destination", [DISABLED_HOST, ImageSource.URLS])
def test_trackers_that_upload_no_screenshots_get_no_stand_ins(destination: Any) -> None:
    context = ProcessingContext()
    context.shared_data.loaded_images = [Path("1.png")]
    context.shared_data.tracker_image_hosts[AITHER] = ImageUploadFromTo(
        ImageSource.IMAGES, destination
    )
    backend = cast(ProcessBackEnd, object.__new__(ProcessBackEnd))

    assert backend.stand_in_images(context, [AITHER]) == {}


def test_links_already_uploaded_are_kept_and_the_rest_stood_in_for() -> None:
    host = ImageHostRef(ImageHost.PIXHOST)
    context = ProcessingContext()
    shared = context.shared_data
    shared.loaded_images = [Path("1.png"), Path("2.png")]
    shared.tracker_image_hosts[AITHER] = ImageUploadFromTo(ImageSource.IMAGES, host)
    shared.uploaded_images_by_host[host] = {0: REAL[0]}
    backend = cast(ProcessBackEnd, object.__new__(ProcessBackEnd))

    assert backend.stand_in_images(context, [AITHER]) == {
        AITHER: {0: REAL[0], 1: stand_in_image(1)}
    }


def test_an_edited_nfo_is_uploaded_with_the_real_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    context = _context(tmp_path)
    backend = _backend(monkeypatch)
    _record_titles(backend, monkeypatch)
    monkeypatch.setattr(
        backend, "render_release_data", lambda *_a: {AITHER: {"title": "T", "nfo": "x"}}
    )
    monkeypatch.setattr(
        backend, "handle_images_for_trackers", lambda *_a, **_k: {AITHER: REAL}
    )

    backend.process_trackers(
        **_kwargs(context, tmp_path),
        phase=RunPhase.PREPARE,
        nfo_edits={AITHER: f"mine {stand_in_image(0).url}"},
    )
    written = (tmp_path / "aither" / "release.nfo").read_text(encoding="utf-8")
    assert written == "mine https://host/a.png"

    with pytest.raises(ProcessError, match="Nothing was uploaded to a tracker"):
        backend.process_trackers(
            **_kwargs(_context(tmp_path), tmp_path),
            phase=RunPhase.PREPARE,
            nfo_edits={AITHER: str(stand_in_image(9).url)},
        )
