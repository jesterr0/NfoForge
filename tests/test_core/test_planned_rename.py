"""A reviewed run renames once its review is answered, and shows the new names
in it before then."""

from pathlib import Path
from typing import Any, cast

from pymediainfo import MediaInfo
import pytest

from nfoforge.backend.jobs import load_job
from nfoforge.backend.jobs.codec import context_from_dict, context_to_dict
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.rename_files import RenameExecutor, RenamePlan, RenameResult
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.utils.media_info_utils import MinimalMediaInfo
from nfoforge.config.config import ConfigManager
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.rename.planned import planned_names
from nfoforge.core.workflow.decisions import DECLINED, Decision
from nfoforge.core.workflow.engine import Workflow
from nfoforge.core.workflow.events import CollectingSink
from nfoforge.core.workflow.review import review_text
from nfoforge.core.workflow.stages import Stage
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.exceptions import ProcessError
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.series import build_series_release_info
from nfoforge.server.questions import question_payload
from tests.job_helpers import write_sample_media
from tests.test_core.test_upload_review import ReviewedProcess, _reviewed
from tests.test_core.test_workflow_engine import (
    FakeSearch,
    _row,
    config,
    movie,
    rendered_name,
)
from tests.test_core.test_workflow_screenshots import (
    FakeImages,
    shots_config,
)

__all__ = ["config", "movie", "rendered_name", "shots_config"]  # fixtures

NEW_NAME = "The.Movie.2024.mkv"


# --------------------------------------------------------------------------
# the names, before and after
# --------------------------------------------------------------------------
def _payload(files: list[Path], input_path: Path) -> MediaInputPayload:
    payload = MediaInputPayload(input_path=input_path, file_list=list(files))
    for path in files:
        payload.file_list_mediainfo[path] = cast(MediaInfo, MediaInfo.parse(path))
    return payload


def _single(tmp_path: Path) -> tuple[MediaInputPayload, RenamePlan]:
    media = write_sample_media(tmp_path)
    # MediaInfo remarks on an extension that does not fit the format
    new = media.with_name(NEW_NAME).with_suffix(media.suffix)
    plan = RenamePlan.build({media: new}, media)
    return _payload([media], media), plan


def _pack(tmp_path: Path) -> tuple[MediaInputPayload, RenamePlan]:
    """Two seasons in a folder: the root, a season folder and files move, and
    one file only moves because its folder does."""
    root, new_root = tmp_path / "show", tmp_path / "The.Show"
    sources = [root / "s1" / "a.mkv", root / "s1" / "b.mkv", root / "s2" / "c.mkv"]
    sample = write_sample_media(tmp_path)
    for path in sources:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(sample.read_bytes())
    payload = _payload(sources, root)
    payload.series_episode_map = {
        path: {"season": 1, "episode": number} for number, path in enumerate(sources, 1)
    }
    return payload, RenamePlan.build(
        {
            sources[0]: new_root / "The.Show.S01" / "The.Show.S01E01.mkv",
            sources[1]: new_root / "The.Show.S01" / "The.Show.S01E02.mkv",
            sources[2]: new_root / "s2" / "c.mkv",
        },
        root,
        directory_targets={root: new_root, root / "s1": new_root / "The.Show.S01"},
    )


def _shown(payload: MediaInputPayload) -> dict[str, Any]:
    """Everything titles and NFOs read from the names."""
    context = ProcessingContext(media_input=payload)
    return {
        "input": payload.input_path,
        "directory": payload.input_is_directory(),
        "available": payload.source_available(),
        "files": list(payload.file_list),
        "mediainfo": list(payload.file_list_mediainfo),
        "episodes": payload.series_episode_map,
        "release": build_series_release_info(payload),
        "full": [
            MinimalMediaInfo(path).get_full_mi_str(True) for path in payload.file_list
        ],
        "short": [
            MinimalMediaInfo(path).get_minimal_mi_str() for path in payload.file_list
        ],
        "nfo": TokenReplacer(
            media_input_obj=payload,
            jinja_engine=context.jinja_engine,
            token_string="{{ media_info }} {{ media_info_short }} {{ media_file }}",  # noqa: S106
            media_search_obj=context.media_search,
        ).get_output(),
    }


@pytest.mark.parametrize("release", [_single, _pack])
def test_planned_names_are_what_the_rename_makes_them(
    tmp_path: Path, release: Any
) -> None:
    payload, plan = release(tmp_path)
    before = _shown(payload)
    payload.rename_plan = plan

    with planned_names(payload):
        planned = _shown(payload)
        assert not payload.require_first_file().exists()

    assert _shown(payload) == before  # put back
    result = RenameExecutor.execute(plan)
    assert result.success, result.message
    payload.apply_rename_mapping(result.path_mapping, result.updated_input_path)
    payload.rename_plan = None
    assert planned == _shown(payload)
    assert planned != before


def test_an_error_puts_the_names_back(tmp_path: Path) -> None:
    payload, payload.rename_plan = _single(tmp_path)
    before = _shown(payload)

    with pytest.raises(RuntimeError), planned_names(payload):
        raise RuntimeError

    assert _shown(payload) == before


def test_a_saved_job_keeps_its_held_rename(tmp_path: Path) -> None:
    context, restored = ProcessingContext(), ProcessingContext()
    payload, plan = _pack(tmp_path)
    context.media_input.input_path = payload.input_path
    context.media_input.file_list_mediainfo.update(payload.file_list_mediainfo)
    context.media_input.rename_plan = plan

    context_from_dict(context_to_dict(context), restored)

    assert restored.media_input.rename_plan == plan


def test_nothing_else_uploads_a_release_still_to_be_renamed(tmp_path: Path) -> None:
    context = ProcessingContext()
    payload, plan = _single(tmp_path)
    context.media_input.input_path = payload.input_path
    context.media_input.rename_plan = plan
    backend = cast(ProcessBackEnd, object.__new__(ProcessBackEnd))
    unused = cast(Any, None)

    with pytest.raises(ProcessError, match="still to be renamed"):
        backend.process_trackers({}, unused, unused, unused, unused, unused, context)


# --------------------------------------------------------------------------
# in a run
# --------------------------------------------------------------------------
class NamedProcess(ReviewedProcess):
    """Notes the name each part of the upload was given."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.names: list[tuple[str, str]] = []

    async def dupe_checks(self, processing_queue: Any, **kwargs: Any) -> Any:
        payload = kwargs["media_input_payload"]
        self.names.append(("dupes", payload.require_first_file().name))
        return await super().dupe_checks(processing_queue)

    def render_release_data(self, context: Any, trackers: Any, *args: Any) -> Any:
        self.names.append(("review", context.media_input.require_first_file().name))
        return super().render_release_data(context, trackers, *args)

    def process_trackers(self, **kwargs: Any) -> None:
        media = kwargs["context"].media_input.require_first_file()
        assert media.is_file()
        self.names.append(("upload", media.name))
        super().process_trackers(**kwargs)


def _run(config: ConfigManager, process: NamedProcess, ask: Any) -> Workflow:
    return Workflow(
        config,
        sink=CollectingSink(),
        ask=ask,
        process_backend=cast(Any, process),
        search_backend=cast(Any, FakeSearch({"42": _row("42")})),
        images_backend=cast(Any, FakeImages()),
    )


@pytest.mark.usefixtures("rendered_name")
def test_files_are_renamed_only_after_the_review(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    seen: list[Decision] = []

    def ask(decision: Decision) -> Any:
        seen.append(decision)
        assert movie.is_file()
        return True

    result = _run(config, process, ask).start(_reviewed(movie, rename=None))

    assert result.state is JobState.COMPLETE, result.error
    assert [decision.id for decision in seen] == ["rename", "overview"]
    assert "once the upload is approved" in seen[0].prompt
    assert process.names == [
        ("dupes", NEW_NAME),
        ("review", NEW_NAME),
        ("upload", NEW_NAME),
    ]
    assert not movie.exists()
    renames = [{"from": movie.name, "to": NEW_NAME}]
    assert question_payload(seen[1])["renames"] == renames
    assert f"{movie.name} -> {NEW_NAME}" in review_text(seen[1])


@pytest.mark.usefixtures("rendered_name")
@pytest.mark.parametrize("mode", [AutomationMode.INTERACTIVE, AutomationMode.SAFE])
def test_a_review_left_open_renames_nothing_until_it_is_answered(
    config: ConfigManager, movie: Path, mode: AutomationMode
) -> None:
    process = NamedProcess()
    answers: list[Any] = [DECLINED, True]
    workflow = _run(config, process, lambda _d: answers.pop(0))

    stopped = workflow.start(_reviewed(movie, rename=True, mode=mode))
    assert stopped.job_path is not None
    assert movie.is_file()

    given = {"overview": True} if mode is AutomationMode.SAFE else None
    done = workflow.resume(stopped.job_path, given)

    assert done.state is JobState.COMPLETE, done.error
    assert process.names[-1] == ("upload", NEW_NAME)
    assert movie.with_name(NEW_NAME).is_file()
    assert not movie.exists()


@pytest.mark.usefixtures("rendered_name")
def test_a_name_already_taken_fails_before_the_review(
    config: ConfigManager, movie: Path
) -> None:
    movie.with_name(NEW_NAME).write_bytes(b"other")
    asked: list[Decision] = []

    result = _run(config, NamedProcess(), asked.append).start(
        _reviewed(movie, rename=True)
    )

    assert result.state is JobState.FAILED
    assert result.stage is Stage.RENAME
    assert "already exists" in (result.error or "")
    assert not asked


@pytest.mark.usefixtures("rendered_name")
def test_a_rename_that_fails_uploads_nothing_and_can_be_resumed(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    taken = movie.with_name(NEW_NAME)
    workflow = _run(config, process, lambda _d: taken.write_bytes(b"x") and True)
    failed = workflow.start(_reviewed(movie, rename=True))

    assert failed.state is JobState.FAILED
    assert "already exists" in (failed.error or "")
    assert not process.uploaded
    assert movie.is_file()
    assert failed.job_path is not None
    taken.unlink()

    done = _run(config, process, lambda _d: True).resume(failed.job_path)

    assert done.state is JobState.COMPLETE, done.error
    assert taken.is_file()


@pytest.mark.usefixtures("rendered_name")
def test_a_rename_left_half_done_is_planned_again(
    config: ConfigManager, movie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    half = movie.with_name("half.mkv")

    def broken(_plan: RenamePlan) -> RenameResult:
        movie.rename(half)
        return RenameResult(False, {movie: half}, half, "disk trouble", False)

    process = NamedProcess()
    workflow = _run(config, process, lambda _d: True)
    with monkeypatch.context() as patch:
        patch.setattr(RenameExecutor, "execute", broken)
        failed = workflow.start(_reviewed(movie, rename=True))
    assert failed.stage is Stage.RENAME
    assert failed.job_path is not None
    assert load_job(failed.job_path).stage == "rename"

    done = workflow.resume(failed.job_path)

    assert done.state is JobState.COMPLETE, done.error
    assert movie.with_name(NEW_NAME).is_file()


# --------------------------------------------------------------------------
# dupes, before the screenshots
# --------------------------------------------------------------------------
def _early(
    config: ConfigManager, movie: Path, process: NamedProcess, ask: Any, **kwargs: Any
) -> tuple[Any, FakeImages]:
    workflow = _run(config, process, ask)
    images = cast(FakeImages, workflow.images_backend)
    base = {"no_screenshots": False, "image_host": "Disabled"}
    return workflow.start(_reviewed(movie, **(base | kwargs))), images


def test_a_release_everybody_has_is_asked_about_before_screenshots(
    shots_config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess(dupes=("Other.Release",))
    asked: list[Decision] = []

    def ask(decision: Decision) -> Any:
        asked.append(decision)
        return False

    result, images = _early(shots_config, movie, process, ask)

    assert result.state is JobState.FAILED
    assert result.stage is Stage.SCREENSHOTS
    assert [decision.id for decision in asked] == ["dupes_found"]
    assert question_payload(asked[0])["listing"] == ["Aither: Other.Release"]
    assert images.calls == 0

    answers: list[Any] = [True, ["AITHER"]]
    workflow = _run(shots_config, process, lambda _d: answers.pop(0))
    done = workflow.resume(result.job_path)

    assert done.state is JobState.COMPLETE, done.error
    assert not answers  # the "no" was not carried over; the review still came


@pytest.mark.parametrize(
    "kwargs", [{"skip_dupe_check": True}, {"review": False, "mode": "unattended"}]
)
def test_other_runs_are_not_asked_early(
    shots_config: ConfigManager, movie: Path, kwargs: dict[str, Any]
) -> None:
    if "mode" in kwargs:
        kwargs = kwargs | {"mode": AutomationMode(kwargs["mode"])}
    process = NamedProcess(dupes=("Other.Release",))
    asked: list[str] = []

    _result, images = _early(
        shots_config, movie, process, lambda d: asked.append(d.id) or True, **kwargs
    )

    assert "dupes_found" not in asked
    assert images.calls == 1
