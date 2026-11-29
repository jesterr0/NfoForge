from pathlib import Path
from typing import cast

from pymediainfo import MediaInfo
import pytest

from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import ConfigPaths
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.frontend.custom_widgets.auto_accept_preview_dialog import AutoAcceptChoice
from nfoforge.frontend.global_signals import GSigs
from nfoforge.frontend.windows.image_viewer import ImageViewer
from nfoforge.frontend.wizards import images as images_module
from nfoforge.frontend.wizards.images import ImagesPage, QueuedWorker
from nfoforge.packages.custom_types import ComparisonPair
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.payloads.script import ScriptValues
from tests.repo_paths import build_app_paths

VPY_WITH_CROP = (
    "clip = core.lsmas.LWLibavSource(source)\n"
    "clip = core.std.Crop(clip, left=0, right=0, top=138, bottom=138)\n"
)
VPY_WITHOUT_CROP = "clip = core.lsmas.LWLibavSource(source)\n"


def _paths(tmp_path: Path) -> ConfigPaths:
    return build_app_paths(tmp_path)


class _DialogSpy:
    """Stands in for CropWidgetDialog so tests can assert on prompting."""

    instances: list["_DialogSpy"] = []
    result: ScriptValues | None = None

    def __init__(self, parent: object = None) -> None:
        self.loaded_script: Path | None = None
        _DialogSpy.instances.append(self)

    def load_script(self, script_path: Path) -> None:
        self.loaded_script = script_path

    def exec_crop(self) -> ScriptValues | None:
        return _DialogSpy.result


def _make_images_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crop_mode: Cropping,
    ss_mode: ScreenShotMode = ScreenShotMode.ADV_SS_COMP,
    script: Path | None = None,
    comparison: bool = True,
) -> tuple[ImagesPage, list[ScriptValues | None]]:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )

    manager = ConfigManager("test", _paths(tmp_path))
    manager.settings.screenshots.mode = ss_mode
    manager.settings.screenshots.crop_mode = crop_mode

    encode = tmp_path / "Movie.2020.1080p.BluRay.x264-GRP.mkv"
    source = tmp_path / "Movie.2020.1080p.remux.mkv"
    encode.touch()
    source.touch()

    media_input = MediaInputPayload(
        input_path=encode,
        media_type=MediaType.MOVIE,
        file_list=[encode],
        file_list_mediainfo={
            encode: cast(MediaInfo, object()),
            source: cast(MediaInfo, object()),
        },
        comparison_pair=(
            ComparisonPair(source=source, media=encode, script=script)
            if comparison
            else None
        ),
    )
    context = ProcessingContext(
        media_input=media_input,
        media_search=MediaSearchPayload(media_type=MediaType.MOVIE, title="Movie"),
    )

    page = ImagesPage(config=manager, context=context, parent=None)  # type: ignore[arg-type]

    # the source and encode differ in resolution, which is what puts the crop
    # logic in play at all
    monkeypatch.setattr(
        "nfoforge.core.screenshots.plan.compare_resolutions", lambda *_: False
    )

    generated: list[ScriptValues | None] = []
    monkeypatch.setattr(
        ImagesPage,
        "_execute_image_generation",
        lambda self, script_values=None, re_sync=0: generated.append(script_values),
    )

    _DialogSpy.instances = []
    _DialogSpy.result = None
    monkeypatch.setattr("nfoforge.frontend.wizards.images.CropWidgetDialog", _DialogSpy)

    return page, generated


class _FakeVideoTrack:
    height = 1080


class _FakeMediaInfo:
    video_tracks = [_FakeVideoTrack()]


def _images_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ImagesPage:
    """Build a real ImagesPage ready to drive `_generate_finished` and the real
    (unstubbed) `_execute_image_generation` -> `_start_queued_worker` path,
    without touching real media or shelling out to ffmpeg.

    Unlike `_make_images_page`, this does not stub out `_execute_image_generation`
    itself, since the worker-parenting test needs the real construction path.
    """
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )

    manager = ConfigManager("test", _paths(tmp_path))
    manager.settings.screenshots.mode = ScreenShotMode.BASIC_SS_GEN
    manager.settings.dependencies.ffmpeg = tmp_path / "ffmpeg"

    media_file = tmp_path / "Movie.2020.1080p.BluRay.x264-GRP.mkv"
    media_file.touch()

    media_input = MediaInputPayload(
        input_path=media_file,
        media_type=MediaType.MOVIE,
        working_dir=tmp_path / "workdir",
        file_list=[media_file],
        file_list_mediainfo={media_file: cast(MediaInfo, _FakeMediaInfo())},
        comparison_pair=None,
    )
    context = ProcessingContext(
        media_input=media_input,
        media_search=MediaSearchPayload(media_type=MediaType.MOVIE, title="Movie"),
    )

    page = ImagesPage(config=manager, context=context, parent=None)  # type: ignore[arg-type]

    # `_generate_finished` builds a real ImageViewer from `image_dir`, which
    # requires at least one file matching `img_comparison/*.png` to exist.
    image_dir = tmp_path / "images"
    (image_dir / "img_comparison").mkdir(parents=True)
    (image_dir / "img_comparison" / "0.png").touch()
    (image_dir / "img_selected").mkdir()
    page.image_dir = image_dir

    return page


def test_regenerating_deletes_the_previous_image_viewer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second generation must not leave the first viewer alive.

    The re-sync loop can run this many times, so an undeleted viewer per run
    is unbounded growth.
    """
    page = _images_page(tmp_path, monkeypatch)
    deleted: list[object] = []
    original = ImageViewer.deleteLater
    monkeypatch.setattr(
        ImageViewer,
        "deleteLater",
        lambda self: (deleted.append(self), original(self))[1],
    )

    page._generate_finished(0)
    first = page.image_viewer
    page._generate_finished(0)

    assert first is not None
    assert first in deleted
    assert page.image_viewer is not first


def test_exit_viewer_routes_to_load_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Proves the connection still works after replacing the lambda with a
    bound slot.

    `ImageViewer.exit_viewer` is declared as `Signal(list)` (it carries the
    selected images, not an index), so the emitted value below is a list of
    Paths, not an int.
    """
    page = _images_page(tmp_path, monkeypatch)
    calls: list[tuple[list[Path], bool]] = []
    monkeypatch.setattr(
        page, "_load_images", lambda images, reload: calls.append((images, reload))
    )

    page._generate_finished(0)
    assert page.image_viewer is not None
    selected = [tmp_path / "selected_0.png", tmp_path / "selected_1.png"]
    page.image_viewer.exit_viewer.emit(selected)

    assert calls == [(selected, True)]


def test_a_viewer_that_fails_to_open_still_re_enables_the_main_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`_execute_image_generation` disables the main window before starting the
    worker, and on the success path opening the viewer is the only thing that
    re-enables it. The viewer raises for real reasons -- no frames produced, an
    empty comparison set -- and if that is left to escape the slot the window
    stays disabled for the rest of the session, which is indistinguishable from
    a freeze right after image generation.
    """
    page = _images_page(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "nfoforge.frontend.wizards.images.ImageViewer",
        lambda **kwargs: (_ for _ in ()).throw(IndexError("list index out of range")),
    )
    warned: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "nfoforge.frontend.wizards.images.QMessageBox.critical",
        lambda parent, title, text, *a, **kw: warned.append((title, text)),
    )
    enabled: list[bool] = []
    page.config.settings.screenshots.mode = ScreenShotMode.BASIC_SS_GEN
    GSigs().main_window_set_disabled.connect(enabled.append)

    try:
        page._generate_finished(0)
    finally:
        GSigs().main_window_set_disabled.disconnect(enabled.append)

    assert page.image_viewer is None
    # False == "re-enable the window"
    assert enabled == [False]
    assert warned and "viewer could not be opened" in warned[0][1]


def test_screenshot_worker_is_parented_to_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a parent, only a Python attribute keeps the C++ QThread alive."""
    page = _images_page(tmp_path, monkeypatch)
    # `_execute_image_generation` runs for real up through worker construction;
    # only the thread's actual (ffmpeg-shelling) execution is stubbed out.
    monkeypatch.setattr(QueuedWorker, "start", lambda self: None)

    page._execute_image_generation()

    assert page.queued_worker is not None
    assert page.queued_worker.parent() is page


def test_regenerating_deletes_the_previous_screenshot_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Parenting the worker moved ownership to C++, so rebinding the Python
    attribute no longer frees it. The re-sync loop can run many times, so a
    worker left behind per run is unbounded growth.
    """
    page = _images_page(tmp_path, monkeypatch)
    monkeypatch.setattr(QueuedWorker, "start", lambda self: None)
    deleted: list[object] = []
    original = QueuedWorker.deleteLater
    monkeypatch.setattr(
        QueuedWorker,
        "deleteLater",
        lambda self: (deleted.append(self), original(self))[1],
    )

    page._execute_image_generation()
    first = page.queued_worker
    page._execute_image_generation()

    assert first is not None
    assert first in deleted
    assert page.queued_worker is not first


def test_a_running_screenshot_worker_is_never_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deleting a running QThread aborts the process outright, so the
    `isRunning()` early return is what makes the delete-on-rebind safe. This
    locks the guard rather than the delete: without it the test above would
    still pass while a live worker got deleted underneath a running thread.
    """
    page = _images_page(tmp_path, monkeypatch)
    monkeypatch.setattr(QueuedWorker, "start", lambda self: None)

    page._execute_image_generation()
    first = page.queued_worker
    assert first is not None

    deleted: list[object] = []
    original = QueuedWorker.deleteLater
    monkeypatch.setattr(
        QueuedWorker,
        "deleteLater",
        lambda self: (deleted.append(self), original(self))[1],
    )
    monkeypatch.setattr(QueuedWorker, "isRunning", lambda self: True)

    page._execute_image_generation()

    assert deleted == []
    assert page.queued_worker is first


def test_manual_crop_with_script_applies_values_without_prompting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression guard: with a comparison script supplying crop values, manual
    crop mode opened the crop dialog pre-filled with the script instead of
    applying it, so a flow that used to need one click on Generate now needed
    the user to confirm the dialog too."""
    script = tmp_path / "compare.vpy"
    script.write_text(VPY_WITH_CROP, encoding="utf-8")
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.MANUAL, script=script
    )

    page._generate_images()

    assert not _DialogSpy.instances, "crop dialog must not be shown"
    assert len(generated) == 1
    script_values = generated[0]
    assert script_values
    assert script_values.crop_values
    assert script_values.crop_values.top == 138
    assert script_values.crop_values.bottom == 138


def test_auto_crop_with_script_still_applies_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "compare.vpy"
    script.write_text(VPY_WITH_CROP, encoding="utf-8")
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.AUTO, script=script
    )

    page._generate_images()

    assert not _DialogSpy.instances
    assert len(generated) == 1
    assert generated[0]
    assert generated[0].crop_values


def test_manual_crop_without_script_prompts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.MANUAL, script=None
    )
    _DialogSpy.result = ScriptValues()

    page._generate_images()

    assert len(_DialogSpy.instances) == 1
    assert _DialogSpy.instances[0].loaded_script is None
    assert generated == [ScriptValues()]


def test_manual_crop_with_script_lacking_crop_values_prompts_prefilled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A script carrying no crop values can't drive the crop, so manual mode
    still prompts, with the script pre-loaded for the user to work from."""
    script = tmp_path / "compare.vpy"
    script.write_text(VPY_WITHOUT_CROP, encoding="utf-8")
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.MANUAL, script=script
    )
    _DialogSpy.result = ScriptValues()

    page._generate_images()

    assert len(_DialogSpy.instances) == 1
    assert _DialogSpy.instances[0].loaded_script == script
    assert generated == [ScriptValues()]


def test_manual_crop_cancelled_dialog_falls_back_to_plain_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.MANUAL, script=None
    )
    _DialogSpy.result = None

    page._generate_images()

    assert len(_DialogSpy.instances) == 1
    assert generated == [None]


def test_disabled_crop_ignores_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Crop disabled means disabled, even when a script carries crop values."""
    script = tmp_path / "compare.vpy"
    script.write_text(VPY_WITH_CROP, encoding="utf-8")
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.DISABLED, script=script
    )

    page._generate_images()

    assert not _DialogSpy.instances
    assert generated == [None]


def test_basic_mode_skips_crop_logic_entirely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "compare.vpy"
    script.write_text(VPY_WITH_CROP, encoding="utf-8")
    page, generated = _make_images_page(
        tmp_path,
        monkeypatch,
        Cropping.MANUAL,
        ss_mode=ScreenShotMode.BASIC_SS_GEN,
        script=script,
    )

    page._generate_images()

    assert not _DialogSpy.instances
    assert generated == [None]


def test_no_comparison_pair_skips_crop_logic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, generated = _make_images_page(
        tmp_path, monkeypatch, Cropping.MANUAL, comparison=False
    )

    page._generate_images()

    assert not _DialogSpy.instances
    assert generated == [None]


class _PreviewStub:
    """Stands in for AutoAcceptPreviewDialog, answering with `choice`."""

    choice = AutoAcceptChoice.NONE
    shown: list[list[Path]] = []

    def __init__(self, images: list[Path], parent: object = None) -> None:
        _PreviewStub.shown.append(list(images))
        self.choice = _PreviewStub.choice

    def exec(self) -> int:
        return 0

    def deleteLater(self) -> None:
        pass


def _preview_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, choice: AutoAcceptChoice
) -> tuple[ImagesPage, list[Path]]:
    page = _images_page(tmp_path, monkeypatch)
    images = [tmp_path / "01a_source.png", tmp_path / "01b_encode.png"]
    monkeypatch.setattr(page, "_auto_accepted_images", lambda: images)
    _PreviewStub.choice = choice
    _PreviewStub.shown = []
    monkeypatch.setattr(
        "nfoforge.frontend.wizards.images.AutoAcceptPreviewDialog", _PreviewStub
    )
    return page, images


def test_auto_accepted_images_are_shown_before_they_are_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, images = _preview_page(tmp_path, monkeypatch, AutoAcceptChoice.USE)
    loaded: list[tuple[list[Path], bool]] = []
    monkeypatch.setattr(
        page, "_load_images", lambda imgs, generated: loaded.append((imgs, generated))
    )

    page._generate_finished(0)

    assert _PreviewStub.shown == [images]
    assert loaded == [(images, True)]
    assert page.image_viewer is None


def test_closing_the_preview_uses_nothing_and_leaves_the_page_idle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, _images = _preview_page(tmp_path, monkeypatch, AutoAcceptChoice.NONE)
    page.generate_images.setEnabled(False)
    loaded: list[object] = []
    monkeypatch.setattr(page, "_load_images", lambda *a: loaded.append(a))

    page._generate_finished(0)

    assert loaded == []
    assert page.image_viewer is None
    assert page.generate_images.isEnabled()
    assert page.isComplete()


def test_regenerate_and_pick_runs_again_with_the_viewer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page, _images = _preview_page(tmp_path, monkeypatch, AutoAcceptChoice.REVIEW)
    script_values = ScriptValues()
    page.script_values = script_values
    runs: list[tuple[ScriptValues | None, bool]] = []
    monkeypatch.setattr(
        page,
        "_execute_image_generation",
        lambda script_values=None, re_sync=0: runs.append(
            (script_values, page._review_this_run)
        ),
    )

    page._generate_finished(0)

    # the crop is kept, and the new run skips auto-accept
    assert runs == [(script_values, True)]


def test_the_review_run_asks_for_no_auto_accept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _images_page(tmp_path, monkeypatch)
    monkeypatch.setattr(QueuedWorker, "start", lambda self: None)
    asked: list[bool | None] = []
    real_plan = images_module.plan_screenshots

    def plan_spy(*args: object, auto_accept: bool | None = None, **kwargs: object):
        asked.append(auto_accept)
        return real_plan(*args, auto_accept=auto_accept, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(images_module, "plan_screenshots", plan_spy)

    page._execute_image_generation()
    page._regenerate_for_review()

    assert asked == [None, False]
