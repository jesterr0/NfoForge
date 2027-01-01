"""Shared pytest fixtures/config for the whole suite."""

from dataclasses import dataclass
from pathlib import Path
import struct
import wave

from pymediainfo import MediaInfo
import pytest
from torf import Torrent

from nfoforge.backend.jobs import (
    SavedJob,
    base_torrent_snapshot,
    build_job,
    capture_mediainfo,
    capture_nfos,
    context_to_dict,
    copy_images,
    job_dir,
    save_job,
)
from nfoforge.backend.jobs.models import JobSummary
from nfoforge.backend.utils.example_parsed_movie_data import (
    EXAMPLE_MEDIA_INPUT_PAYLOAD as MOVIE_EXAMPLE_PAYLOAD,
)
from nfoforge.backend.utils.example_parsed_series_data import (
    EXAMPLE_MEDIA_INPUT_PAYLOAD as SERIES_EXAMPLE_PAYLOAD,
)
from nfoforge.backend.utils.lookup_cache import LOOKUPS
from nfoforge.config.paths import (
    DATA_DIR_ENV_VAR,
    DEV_PLUGINS_ENV_VAR,
    LOCATION_FILE_NAME,
)
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.image_host import ImageHost, ImageSource
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.packages.custom_types import ImageUploadData, ImageUploadFromTo
from nfotokens.utils.media_info_utils import clear_restored_mediainfo

# The logger picks its file as it is imported, before any fixture can move the
# data folder, so it would write to the developer's own logs and push real ones
# out of those that are kept. pytest shows what a failed test logged anyway.
# Set here rather than in a fixture to also cover collection, and the
# `packages/nfotokens` tests when they run along with these.
LOG.file_logging = False


@pytest.fixture(autouse=True)
def _sandbox_every_data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point every root at a throwaway directory, for every test.

    Path resolution is not read-only: ``ConfigOperations._load`` calls
    ``default_working_dir(ensure_exists=True)`` for any configuration with no
    explicit working directory, which creates whatever it resolves to. Left
    alone that is the directory a real installation keeps its saved jobs, index
    cache and run output in, and ``default_paths`` would resolve the state root
    to the checkout's own ``runtime`` tree -- a developer's live configuration.
    Neither is somewhere a test may write.

    Setting the override rather than patching ``data_root`` means the real
    resolution runs, so this sandboxes through the same code path a rehearsal
    uses instead of replacing it. A test that needs different resolution sets
    its own value or deletes this one, and several do.

    The development plugin roots are cleared for the same reason, in the other
    direction. Whoever is running the suite may well have that variable set --
    it is what a plugin developer sets and leaves set -- and the loader would
    then import their working tree into the test process, which is neither the
    plugin the test wrote nor code the suite has any business executing.
    """
    monkeypatch.setenv(DATA_DIR_ENV_VAR, str(tmp_path / "user_data"))
    monkeypatch.delenv(DEV_PLUGINS_ENV_VAR, raising=False)
    # a test does not wait for a share to come back
    monkeypatch.setattr("nfoforge.backend.media_info_reader._RETRY_AFTER", (0.0, 0.0))
    # VideoForge's records on the developer's computer are not a test's
    monkeypatch.setattr(
        "nfoforge.backend.utils.encode_log.videoforge_data_dir", lambda: None
    )

    # The location file lives in the real per-user directory, and the tests
    # that delete the override above would otherwise read whatever folder the
    # developer running them has moved their own data to.
    monkeypatch.setattr(
        "nfoforge.config.paths.location_file",
        lambda: tmp_path / "default_data" / LOCATION_FILE_NAME,
    )


@pytest.fixture(autouse=True)
def _clear_example_payload_analysis_caches() -> None:
    """Reset the shared example payloads' derived-value caches.

    Both example payloads are module-level singletons in production code,
    imported by several test files. Their ``analysis_cache`` would otherwise
    carry values from one test into the next.
    """
    MOVIE_EXAMPLE_PAYLOAD.analysis_cache.clear()
    SERIES_EXAMPLE_PAYLOAD.analysis_cache.clear()


@pytest.fixture(autouse=True)
def _log_everything() -> None:
    """The log level of one test's profile is not another's."""
    LOG.logger.setLevel(LOG.log_level.value)


@pytest.fixture(autouse=True)
def _forget_lookups() -> None:
    """One test's TMDB, TVDB and AniList answers are not another's."""
    LOOKUPS.clear()


# --------------------------------------------------------------------------
# a real source-less job bundle
# --------------------------------------------------------------------------
def write_sample_media(path: Path) -> Path:
    """Write a tiny real media file libmediainfo can actually parse.

    A synthesized WAV keeps this dependency-free -- no encoder needed -- while
    still exercising the real libmediainfo parse/dump path rather than a
    stubbed one.
    """
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(48000)
        handle.writeframes(struct.pack("<" + "h" * 4800, *([0] * 4800)))
    return path


@dataclass(frozen=True)
class SourceLessBundle:
    """A saved job whose media no longer exists, and the paths it remembers."""

    job: SavedJob
    directory: Path
    working_dir: Path
    media: Path
    """Where the media *was*. Deliberately deleted -- do not recreate it."""

    images: list[Path]
    """The screenshots, inside the job directory. Also deleted by
    `strip_images()`."""

    def strip_images(self) -> None:
        """Remove the copied screenshots, leaving only their uploaded URLs.

        This is the state that matters most: a bundle with neither the media
        nor local image files, which can still upload anywhere it already has
        URLs for and must say so clearly anywhere it does not.
        """
        for image in self.images:
            image.unlink(missing_ok=True)


@pytest.fixture
def source_less_bundle(tmp_path: Path) -> SourceLessBundle:
    """A job bundle built by the real save path, with its media then deleted.

    Every "can this run without the source?" assertion is worth more against a
    bundle that genuinely has no source than against a mocked one, because the
    failure being guarded is precisely some code path reaching for a file
    nobody remembered it touched.
    """
    working_dir = tmp_path / "nfoforge"
    media = write_sample_media(tmp_path / "Example.Movie.2024.wav")
    screenshots = tmp_path / "processing" / "images"
    screenshots.mkdir(parents=True)
    originals = []
    for index in range(2):
        shot = screenshots / f"shot{index}.png"
        shot.write_bytes(b"\x89PNG" + bytes([index]))
        originals.append(shot)

    context = ProcessingContext()
    context.media_input.input_path = media
    context.media_input.media_type = MediaType.MOVIE
    context.media_input.working_dir = tmp_path / "working"
    context.media_input.file_list.append(media)
    context.media_input.file_list_mediainfo[media] = MediaInfo.parse(
        media, legacy_stream_display=True
    )
    context.media_input.input_kind = "file"
    context.media_input.content_size = media.stat().st_size
    context.media_search.title = "Example"
    context.media_search.year = 2024

    shared = context.shared_data
    shared.selected_trackers = [TrackerSelection.AITHER]
    shared.loaded_images = list(originals)
    shared.generated_images = True
    shared.tracker_image_hosts[TrackerSelection.AITHER] = ImageUploadFromTo(
        ImageSource.IMAGES, ImageHost.PIXHOST
    )
    uploaded = {
        index: ImageUploadData(url=f"https://pixhost/{index}.png", medium_url=None)
        for index in range(2)
    }
    shared.uploaded_images[TrackerSelection.AITHER] = dict(uploaded)
    shared.uploaded_image_hosts[TrackerSelection.AITHER] = ImageHost.PIXHOST
    shared.uploaded_images_by_host[ImageHost.PIXHOST] = dict(uploaded)
    shared.tracker_release_data[TrackerSelection.AITHER] = {
        "title": "Example 2024 1080p",
        "nfo": "the aither nfo",
    }

    job = build_job(
        "Example (2024)",
        JobSummary(title="Example", year=2024, trackers=["Aither"]),
        {},
        archived=True,
    )
    directory = job_dir(working_dir, job.job_id, ensure_exists=True)

    torrent = Torrent(path=media, private=True)
    torrent.generate()
    torrent.write(directory / "base.torrent")

    mediainfo_assets = capture_mediainfo(directory, [media])
    nfo_assets = capture_nfos(directory, shared.tracker_release_data)
    copied = copy_images(directory, list(originals))

    document = context_to_dict(context, mediainfo_assets, nfo_assets)
    document["shared_data"]["loaded_images"] = [str(image) for image in copied]
    document["base_torrent"] = {
        "media": str(media),
        "snapshot": base_torrent_snapshot(directory / "base.torrent"),
    }
    job.context = document
    save_job(job, working_dir)

    # the point of the fixture: from here nothing may reach for the media
    media.unlink()
    for original in originals:
        original.unlink()
    clear_restored_mediainfo()

    return SourceLessBundle(
        job=job,
        directory=directory,
        working_dir=working_dir,
        media=media,
        images=copied,
    )
