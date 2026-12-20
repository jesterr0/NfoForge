"""Auto-accepted comparisons: how many pairs, when the sync counts as confirmed, and
what FrameForge is asked for."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from nfoforge.backend.images import FrameForgeImageGeneration
from nfoforge.core.screenshots import plan as plan_module
from nfoforge.core.screenshots.plan import (
    accepted_pair_count,
    generate_screenshots,
    sync_confirmed,
)
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.enums.subtitles import SubtitleAlignment


def _shots(count: int, minimum: int, maximum: int) -> SimpleNamespace:
    return SimpleNamespace(
        count=count, min_required_selected=minimum, max_required_selected=maximum
    )


@pytest.mark.parametrize(
    ("count", "minimum", "maximum", "pairs"),
    [
        (20, 4, 12, 6),  # the defaults: no more pairs than the 12 images allowed
        (4, 4, 12, 4),
        (2, 8, 12, 4),  # enough pairs for the 8 images required
        (20, 0, 0, 20),  # no limits: the screenshot count
        (20, 0, 1, 1),
    ],
)
def test_accepted_pair_count(
    count: int, minimum: int, maximum: int, pairs: int
) -> None:
    assert accepted_pair_count(_shots(count, minimum, maximum)) == pairs  # type: ignore[arg-type]


def _plan(tmp_path: Path, **changes: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "auto_accept": True,
        "disc": None,
        "mode": ScreenShotMode.ADV_SS_COMP,
        "frame_forge_path": tmp_path / "FrameForge.exe",
        "output_directory": tmp_path / "images",
    }
    values.update(changes)
    return SimpleNamespace(**values)


def test_no_sync_images_means_confirmed(tmp_path: Path) -> None:
    (tmp_path / "images" / "img_sync").mkdir(parents=True)  # NfoForge pre-creates it
    assert sync_confirmed(_plan(tmp_path)) is True  # type: ignore[arg-type]


def test_sync_images_mean_not_confirmed(tmp_path: Path) -> None:
    sync1 = tmp_path / "images" / "img_sync" / "sync1"
    sync1.mkdir(parents=True)
    (sync1 / "01a_source__100.png").write_bytes(b"png")
    assert sync_confirmed(_plan(tmp_path)) is False  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"auto_accept": False},  # review mode asks for the sync images every time
        {"mode": ScreenShotMode.SIMPLE_SS_COMP},  # no sync check
        {"disc": object()},  # basic generation
        {"frame_forge_path": None},
    ],
)
def test_sync_unknown_outside_auto_accept(tmp_path: Path, changes: dict) -> None:
    assert sync_confirmed(_plan(tmp_path, **changes)) is None  # type: ignore[arg-type]


@pytest.mark.parametrize("version", [(2, 0, 1), (1, 4, 0), None])
def test_frameforge_older_than_3_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: tuple | None
) -> None:
    monkeypatch.setattr(plan_module, "frameforge_version", lambda _path: version)
    plan = _plan(
        tmp_path,
        source_file=tmp_path / "source.mkv",
        source_mediainfo=object(),
        script_values=None,
    )
    with pytest.raises(RuntimeError, match=r"FrameForge 3\.0\.0 or newer is needed"):
        generate_screenshots(plan, object(), object())  # type: ignore[arg-type]


def _frameforge_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    auto_accept: bool,
) -> list[str]:
    source = tmp_path / "source.mkv"
    encode = tmp_path / "release" / "encode.mkv"
    encode.parent.mkdir(parents=True)
    source.write_bytes(b"source")
    encode.write_bytes(b"encode")
    command: list[str] = []
    media_info = SimpleNamespace(
        video_tracks=[SimpleNamespace(other_hdr_format=None, width=1920, height=1080)]
    )
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "ffmpeg.exe").write_bytes(b"exe")
    (tools / "ffprobe.exe").write_bytes(b"exe")
    monkeypatch.setattr(
        FrameForgeImageGeneration,
        "run_frame_forge_command",
        lambda self, args, _signal: command.extend(args) or 0,
    )
    result = FrameForgeImageGeneration().frame_forge_image_generation(
        source_input=source,
        source_file_mi_obj=media_info,  # type: ignore
        media_input=encode,
        media_file_mi_obj=media_info,  # type: ignore
        output_directory=tmp_path / "images",
        total_images=6,
        trim=(20, 20),
        subtitle_color="#ffffff",
        subtitle_outline_color="#000000",
        sub_names=None,
        sub_size=24,
        subtitle_alignment=SubtitleAlignment.CENTER_CENTER,
        crop_mode=Cropping.DISABLED,
        crop_values=None,
        advanced_resize=None,
        re_sync=0,
        frame_forge_path=tmp_path / "FrameForge.exe",
        ffmpeg_path=tools / "ffmpeg.exe",
        signal=object(),  # type: ignore
        auto_accept=auto_accept,
        ffprobe_path=tools / "ffprobe.exe",
    )
    assert result == 0
    return command


def test_auto_accept_asks_for_smart_picks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    command = _frameforge_command(tmp_path, monkeypatch, auto_accept=True)
    assert "--smart-picks" in command
    assert command[command.index("--sync-images") + 1] == "auto"
    assert command[command.index("--comparison-count") + 1] == "6"


def test_review_keeps_every_sync_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    command = _frameforge_command(tmp_path, monkeypatch, auto_accept=False)
    assert "--smart-picks" not in command
    assert "--sync-images" not in command  # FrameForge's default: always


def test_frameforge_gets_ffmpeg_json_progress_and_no_indexer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    command = _frameforge_command(tmp_path, monkeypatch, auto_accept=True)
    assert command[command.index("--progress") + 1] == "json"
    assert command[command.index("--ffmpeg") + 1] == str(
        tmp_path / "tools" / "ffmpeg.exe"
    )
    assert command[command.index("--ffprobe") + 1] == str(
        tmp_path / "tools" / "ffprobe.exe"
    )
    assert "--indexer" not in command
    assert "--source-indexer" not in command
    assert "--encode-index-path" not in command
