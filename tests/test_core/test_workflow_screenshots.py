"""The screenshots stage of a headless run: automatic and reviewed selection,
and resuming without generating the images again."""

from pathlib import Path
from typing import Any

import pytest

from nfoforge.backend.jobs import load_job
from nfoforge.config.config import ConfigManager
from nfoforge.core.screenshots.plan import (
    COMPARISON_DIR_NAME,
    SELECTED_DIR_NAME,
    ScreenshotPlan,
)
from nfoforge.core.screenshots.review import REVIEW_PAGE_NAME
from nfoforge.core.workflow.engine import Workflow
from nfoforge.core.workflow.events import CollectingSink
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.enums.subtitles import SubtitleAlignment
from tests.test_core.test_workflow_engine import (  # noqa: F401 (fixtures)
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    config,
    movie,
)


class FakeImages:
    """Writes `produce` (default: as many as asked) numbered screenshots."""

    def __init__(self, produce: int | None = None) -> None:
        self.produce = produce
        self.calls = 0

    def basic_image_generation(
        self, _media: Path, output: Path, _mi: object, total: int, *_args: object
    ) -> int:
        self.calls += 1
        folder = output / COMPARISON_DIR_NAME
        folder.mkdir(parents=True, exist_ok=True)
        (output / SELECTED_DIR_NAME).mkdir(parents=True, exist_ok=True)
        for number in range(1, (total if self.produce is None else self.produce) + 1):
            (folder / f"{number:02}.png").write_bytes(b"png")
        return 0


def _basic_plan(context: Any, settings: Any, **_kwargs: Any) -> ScreenshotPlan:
    """The plan for basic generation (the sample media has no video to size)."""
    media_input = context.media_input
    media = media_input.file_list[0]
    return ScreenshotPlan(
        mode=ScreenShotMode.BASIC_SS_GEN,
        media_file=media,
        media_mediainfo=media_input.file_list_mediainfo[media],
        source_file=None,
        source_mediainfo=None,
        output_directory=media_input.working_dir / "images",
        total_images=settings.screenshots.count,
        trim=(0, 0),
        subtitle_color="",
        subtitle_outline_color="",
        sub_names=None,
        sub_size=0,
        subtitle_alignment=next(iter(SubtitleAlignment)),
        crop_mode=Cropping.DISABLED,
        script_values=None,
        re_sync=0,
        ffmpeg_path=settings.dependencies.ffmpeg,
        frame_forge_path=None,
    )


@pytest.fixture
def shots_config(
    config: ConfigManager,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> ConfigManager:
    monkeypatch.setattr("nfoforge.core.workflow.steps.plan_screenshots", _basic_plan)
    ffmpeg = tmp_path / "ffmpeg.exe"
    ffmpeg.write_bytes(b"")
    settings = config.settings
    settings.dependencies.ffmpeg = ffmpeg
    shots = settings.screenshots
    shots.enabled = True
    shots.count = 6
    shots.min_required_selected = 2
    shots.max_required_selected = 4
    return config


def _workflow(manager: ConfigManager, images: FakeImages) -> Workflow:
    return Workflow(
        manager,
        sink=CollectingSink(),
        process_backend=FakeProcess(),  # type: ignore[arg-type]
        search_backend=FakeSearch({"42": _row("42")}),  # type: ignore[arg-type]
        images_backend=images,  # type: ignore[arg-type]
    )


def _shots_request(movie: Path, **kwargs: Any) -> ReleaseRequest:  # noqa: F811
    return _request(movie, no_screenshots=False, image_host="Disabled", **kwargs)


def _selected(manager: ConfigManager) -> list[str]:
    work = Path(manager.settings.general.working_dir)
    return sorted(path.name for path in work.rglob(f"{SELECTED_DIR_NAME}/*.png"))


def test_unattended_runs_pick_evenly_up_to_the_maximum(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    images = FakeImages()
    result = _workflow(shots_config, images).start(_shots_request(movie))

    assert result.state is JobState.COMPLETE, result.error
    assert images.calls == 1
    assert _selected(shots_config) == ["01.png", "03.png", "04.png", "06.png"]


def test_a_count_below_the_minimum_is_raised(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    shots_config.settings.screenshots.min_required_selected = 3
    images = FakeImages()
    result = _workflow(shots_config, images).start(
        _shots_request(movie, screenshot_count=1)
    )

    assert result.state is JobState.COMPLETE, result.error
    assert len(_selected(shots_config)) == 3


def test_too_few_produced_is_its_own_question(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    result = _workflow(shots_config, FakeImages(produce=1)).start(_shots_request(movie))

    assert result.state is JobState.FAILED
    assert result.decision is not None
    assert result.decision.id == "screenshots:count"


def test_no_screenshots_produced_fails_instead_of_asking(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    """A pick with nothing to pick from could never be answered."""
    result = _workflow(shots_config, FakeImages(produce=0)).start(
        _shots_request(movie, mode=AutomationMode.SAFE, review_screenshots=True)
    )

    assert result.state is JobState.FAILED
    assert result.decision is None
    assert result.error is not None
    assert "No screenshots were produced" in result.error


def test_review_waits_then_resumes_with_the_same_images(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    images = FakeImages()
    workflow = _workflow(shots_config, images)

    waiting = workflow.start(
        _shots_request(movie, mode=AutomationMode.SAFE, review_screenshots=True)
    )

    assert waiting.state is JobState.WAITING_FOR_INPUT, waiting.error
    assert waiting.decision is not None
    assert waiting.decision.id == "screenshot_pick"
    page = Path(waiting.decision.context["review_page"])
    assert page.name == REVIEW_PAGE_NAME
    assert page.is_file()
    assert waiting.decision.context["candidates"] == 6
    assert waiting.job_path is not None

    done = workflow.resume(waiting.job_path, {"screenshot_pick": "2,5"})

    assert done.state is JobState.COMPLETE, done.error
    assert images.calls == 1  # the reviewed images were kept
    assert _selected(shots_config) == ["02.png", "05.png"]


def test_a_reviewed_pick_outside_the_limits_fails_naming_the_way_back(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    images = FakeImages()
    workflow = _workflow(shots_config, images)
    waiting = workflow.start(
        _shots_request(movie, mode=AutomationMode.SAFE, review_screenshots=True)
    )
    assert waiting.job_path is not None

    failed = workflow.resume(waiting.job_path, {"screenshot_pick": "1-5"})

    assert failed.state is JobState.FAILED
    assert "at most 4" in (failed.error or "")
    assert "--answer screenshot_pick" in (failed.error or "")

    done = workflow.resume(waiting.job_path, {"screenshot_pick": "auto"})

    assert done.state is JobState.COMPLETE, done.error
    assert images.calls == 1
    assert len(_selected(shots_config)) == 4


def test_review_with_nobody_to_ask_is_refused_up_front(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    images = FakeImages()
    result = _workflow(shots_config, images).start(
        _shots_request(movie, review_screenshots=True)
    )

    assert result.state is JobState.FAILED
    assert "--review-screenshots" in (result.error or "")
    assert images.calls == 0
    assert result.job_path is None


def test_a_missing_comparison_source_is_refused_up_front(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    result = _workflow(shots_config, FakeImages()).start(
        _shots_request(movie, comparison_source=tmp_path / "nope.mkv")
    )

    assert result.state is JobState.FAILED
    assert "Comparison source does not exist" in (result.error or "")


def test_a_comparison_source_is_paired_and_saved(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.mkv"
    source.write_bytes(movie.read_bytes())
    workflow = _workflow(shots_config, FakeImages())
    # stop at the search, after the input was read
    workflow.search_backend = FakeSearch({"1": _row("1"), "2": _row("2")})  # type: ignore[assignment]

    result = workflow.start(
        _shots_request(movie, mode=AutomationMode.SAFE, comparison_source=source)
    )

    assert result.state is JobState.WAITING_FOR_INPUT
    assert result.job_path is not None
    pair = load_job(result.job_path).context["media_input"]["comparison_pair"]
    assert Path(pair["source"]) == source
    assert Path(pair["media"]) == movie


def test_an_interactive_dry_run_generates_screenshots_to_review(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
) -> None:
    images = FakeImages()
    asked: list[str] = []
    workflow = _workflow(shots_config, images)
    workflow.ask = lambda decision: asked.append(decision.id) or "2,5"

    result = workflow.start(
        _shots_request(
            movie,
            mode=AutomationMode.INTERACTIVE,
            review_screenshots=True,
            dry_run=True,
        )
    )

    assert result.state is JobState.COMPLETE, result.error
    assert images.calls == 1
    assert "screenshot_pick" in asked
    assert result.job_path is None


@pytest.mark.parametrize(
    ("mode", "review"),
    [(AutomationMode.INTERACTIVE, False), (AutomationMode.SAFE, True)],
)
def test_other_dry_runs_generate_no_screenshots(
    shots_config: ConfigManager,
    movie: Path,  # noqa: F811
    mode: AutomationMode,
    review: bool,
) -> None:
    images = FakeImages()
    workflow = _workflow(shots_config, images)
    workflow.ask = lambda _decision: True

    result = workflow.start(
        _shots_request(movie, mode=mode, review_screenshots=review, dry_run=True)
    )

    assert result.state is JobState.COMPLETE, result.error
    assert images.calls == 0
