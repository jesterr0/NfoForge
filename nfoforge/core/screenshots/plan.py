"""Everything screenshot generation needs, worked out from the run and settings.

The desktop Images page used to assemble these arguments across several
methods and hand them to a worker thread. Here they are one `ScreenshotPlan`,
which the page and a headless run both build and pass to
`generate_screenshots`. What stays with the caller is the interaction: the
page shows a crop dialog and an image viewer, a headless run uses
`auto_select_screenshots`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING

from pymediainfo import MediaInfo

from nfoforge.backend.images import ImagesBackEnd
from nfoforge.backend.utils.frameforge_progress import frameforge_version
from nfoforge.backend.utils.images import compare_resolutions, determine_sub_size
from nfoforge.backend.utils.script_parser import ScriptParser
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.disc import Disc, DiscType, disc_frame_targets
from nfoforge.core.signals import ProgressSignal
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.enums.subtitles import SubtitleAlignment
from nfoforge.packages.custom_types import SubNames
from nfoforge.payloads.script import ScriptValues

MIN_FRAMEFORGE = (3, 0, 0)
"""FrameForge reads video with FFmpeg from 3.0; older builds needed VapourSynth."""

if TYPE_CHECKING:
    from nfoforge.config.models import AppConfig, ScreenshotSettings

COMPARISON_DIR_NAME = "img_comparison"
SELECTED_DIR_NAME = "img_selected"
SYNC_DIR_NAME = "img_sync"

# `01a_source.png` / `01b_encode.png` (FrameForge may append `__<frame>`):
# the number is what pairs a source frame with its encode frame.
_PAIR_NUMBER = re.compile(r"^(\d+)[ab]_")


class CropSource(Enum):
    """Where the crop for a comparison comes from."""

    NONE = auto()
    """Nothing to crop: same resolutions, no comparison, or cropping disabled."""
    SCRIPT = auto()
    """The comparison script describes the crop."""
    MANUAL = auto()
    """Someone has to enter it; the desktop app shows a crop dialog."""


@dataclass(frozen=True, slots=True)
class ScreenshotPlan:
    """The arguments of one screenshot generation run."""

    mode: ScreenShotMode
    media_file: Path
    media_mediainfo: MediaInfo
    source_file: Path | None
    source_mediainfo: MediaInfo | None
    output_directory: Path
    total_images: int
    trim: tuple[int, int]
    subtitle_color: str
    subtitle_outline_color: str
    sub_names: SubNames | None
    sub_size: int
    subtitle_alignment: SubtitleAlignment
    crop_mode: Cropping
    script_values: ScriptValues | None
    re_sync: int
    ffmpeg_path: Path
    frame_forge_path: Path | None
    disc: Disc | None = None
    """A full disc: shots are spread over its feature, not one clip."""
    auto_accept: bool = False
    """The images are used without the viewer when FrameForge confirms the sync
    (see `sync_confirmed`); `total_images` is then what will be used."""
    ffprobe_path: Path | None = None
    """Passed to FrameForge, which reads the video with FFmpeg/FFprobe."""

    @property
    def is_comparison(self) -> bool:
        return self.mode is not ScreenShotMode.BASIC_SS_GEN


def screenshot_mode(context: ProcessingContext, settings: AppConfig) -> ScreenShotMode:
    """The mode generation actually runs in.

    Comparison modes need a comparison pair; without one the configured mode
    falls back to basic generation of the input.
    """
    if not context.media_input.comparison_pair:
        return ScreenShotMode.BASIC_SS_GEN
    if settings.screenshots.mode is ScreenShotMode.ADV_SS_COMP:
        return ScreenShotMode.ADV_SS_COMP
    return ScreenShotMode.SIMPLE_SS_COMP


def resolve_crop(
    context: ProcessingContext, settings: AppConfig
) -> tuple[CropSource, ScriptValues | None]:
    """Where a comparison's crop comes from, with the script's values if any.

    Only a comparison whose source and encode differ in resolution needs one.
    A comparison script is the source of truth for cropping, so when it carries
    usable values they are applied directly rather than asking for crops it
    already describes. Without that, manual crop mode asks.
    """
    crop_mode = settings.screenshots.crop_mode
    pair = context.media_input.comparison_pair
    if settings.screenshots.mode is ScreenShotMode.BASIC_SS_GEN or not pair:
        return CropSource.NONE, None

    mediainfo = context.media_input.file_list_mediainfo
    if not mediainfo:
        raise AttributeError("Failed to get data from comparison pair")
    if compare_resolutions(mediainfo[pair.source], mediainfo[pair.media]):
        return CropSource.NONE, None

    if crop_mode is not Cropping.DISABLED and pair.script:
        values = ScriptParser(pair.script.read_text(encoding="utf-8")).get_data()
        if not values.all_zeros():
            return CropSource.SCRIPT, values
    if crop_mode is Cropping.MANUAL:
        return CropSource.MANUAL, None
    return CropSource.NONE, None


def plan_screenshots(
    context: ProcessingContext,
    settings: AppConfig,
    *,
    script_values: ScriptValues | None = None,
    re_sync: int = 0,
    auto_accept: bool | None = None,
) -> ScreenshotPlan:
    """Work out one generation run.

    `auto_accept` (default: the Auto-accept comparisons setting) only applies to
    advanced comparisons, the mode whose sync FrameForge checks.

    Raises `FileNotFoundError`/`RuntimeError` when the media, the working
    directory or FFmpeg is missing, and `KeyError` when MediaInfo is missing
    for a file.
    """
    media_input = context.media_input
    media_input.require_existing_media_paths(include_comparison=True)
    if not media_input.file_list or not media_input.file_list_mediainfo:
        raise RuntimeError("No files detected in file_list or file_list_mediainfo")
    if not media_input.working_dir:
        raise FileNotFoundError(
            "Failed to locate path to 'working directory for media'"
        )
    ffmpeg = settings.dependencies.ffmpeg
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to generate screenshots")

    shots = settings.screenshots
    mediainfo = media_input.file_list_mediainfo
    pair = media_input.comparison_pair
    if pair:
        media_file, source_file = pair.media, pair.source
        source_mediainfo: MediaInfo | None = mediainfo[source_file]
        sub_names = (
            SubNames(shots.comparison_source_name, shots.comparison_encode_name)
            if shots.comparison_subtitles
            else None
        )
    else:
        media_file, source_file = media_input.file_list[0], None
        source_mediainfo = None
        sub_names = None
    media_mediainfo = mediainfo[media_file]

    mode = screenshot_mode(context, settings)
    if auto_accept is None:
        auto_accept = shots.auto_accept_comparisons
    # a disc always gets basic generation (`generate_screenshots`)
    auto_accept = (
        auto_accept and mode is ScreenShotMode.ADV_SS_COMP and not media_input.discs
    )
    return ScreenshotPlan(
        mode=mode,
        media_file=media_file,
        media_mediainfo=media_mediainfo,
        source_file=source_file,
        source_mediainfo=source_mediainfo,
        output_directory=media_input.working_dir / "images",
        total_images=accepted_pair_count(shots) if auto_accept else shots.count,
        trim=(shots.trim_start, shots.trim_end),
        subtitle_color=shots.subtitle_color,
        subtitle_outline_color=shots.subtitle_outline_color,
        sub_names=sub_names,
        sub_size=determine_sub_size(
            media_mediainfo.video_tracks[0].height,
            shots.subtitle_height_720,
            shots.subtitle_height_1080,
            shots.subtitle_height_2160,
        ),
        subtitle_alignment=shots.subtitle_alignment,
        crop_mode=shots.crop_mode,
        script_values=script_values,
        re_sync=re_sync,
        ffmpeg_path=ffmpeg,
        frame_forge_path=settings.dependencies.frame_forge,
        ffprobe_path=settings.dependencies.ffprobe,
        disc=media_input.discs[0] if media_input.discs else None,
        auto_accept=auto_accept,
    )


def accepted_pair_count(shots: ScreenshotSettings) -> int:
    """Comparison pairs to generate when all of them are used: the screenshot count,
    kept within the selection limits (counted in images, two per pair)."""
    pairs = shots.count
    if shots.max_required_selected:
        pairs = min(pairs, shots.max_required_selected // 2)
    if shots.min_required_selected:
        pairs = max(pairs, -(-shots.min_required_selected // 2))
    return max(1, pairs)


def sync_confirmed(plan: ScreenshotPlan) -> bool | None:
    """Whether FrameForge confirmed the comparison's sync; None when it can't say.

    Only an auto-accept run can say: it asks FrameForge for
    `--sync-images auto`, which writes the img_sync images only when the sync
    check is inconclusive, so their absence is the confirmation.
    """
    if (
        not plan.auto_accept
        or plan.disc is not None
        or plan.mode is not ScreenShotMode.ADV_SS_COMP
        or not plan.frame_forge_path
    ):
        return None
    sync_dir = plan.output_directory / SYNC_DIR_NAME
    return not any(sync_dir.rglob("*.png"))


def generate_screenshots(
    plan: ScreenshotPlan, backend: ImagesBackEnd, progress: ProgressSignal
) -> int:
    """Run the generation `plan` describes. Returns the backend's exit code."""
    crop_values = plan.script_values.crop_values if plan.script_values else None
    if plan.disc is not None:
        # a disc has no source to compare against: always basic generation
        return _generate_disc_screenshots(plan, plan.disc, backend, progress)
    if plan.mode is ScreenShotMode.BASIC_SS_GEN:
        return backend.basic_image_generation(
            plan.media_file,
            plan.output_directory,
            plan.media_mediainfo,
            plan.total_images,
            plan.trim,
            plan.ffmpeg_path,
            progress,
        )

    if not plan.source_file or not plan.source_mediainfo:
        raise RuntimeError("A comparison needs a source file and its MediaInfo")
    if plan.mode is ScreenShotMode.SIMPLE_SS_COMP:
        return backend.comparison_image_generation(
            plan.source_file,
            plan.source_mediainfo,
            plan.media_file,
            plan.media_mediainfo,
            plan.output_directory,
            plan.total_images,
            plan.trim,
            plan.subtitle_color,
            plan.subtitle_outline_color,
            plan.sub_names,
            plan.sub_size,
            plan.crop_mode,
            crop_values,
            plan.ffmpeg_path,
            progress,
            plan.re_sync,
        )

    if not plan.frame_forge_path:
        raise RuntimeError("An advanced comparison needs FrameForge")
    version = frameforge_version(plan.frame_forge_path)
    if version is None or version < MIN_FRAMEFORGE:
        found = ".".join(map(str, version)) if version else "an unknown version"
        raise RuntimeError(
            f"FrameForge {'.'.join(map(str, MIN_FRAMEFORGE))} or newer is needed "
            f"(found {found} at {plan.frame_forge_path})"
        )
    return backend.frame_forge_image_generation(
        plan.source_file,
        plan.source_mediainfo,
        plan.media_file,
        plan.media_mediainfo,
        plan.output_directory,
        plan.total_images,
        plan.trim,
        plan.subtitle_color,
        plan.subtitle_outline_color,
        plan.sub_names,
        plan.sub_size,
        plan.subtitle_alignment,
        plan.crop_mode,
        crop_values,
        plan.script_values.advanced_resize if plan.script_values else None,
        plan.re_sync,
        plan.frame_forge_path,
        plan.ffmpeg_path,
        progress,
        auto_accept=plan.auto_accept,
        ffprobe_path=plan.ffprobe_path,
    )


def _generate_disc_screenshots(
    plan: ScreenshotPlan, disc: Disc, backend: ImagesBackEnd, progress: ProgressSignal
) -> int:
    mediainfo = plan.media_mediainfo
    video = mediainfo.video_tracks[0]
    duration_ms = mediainfo.general_tracks[0].duration
    # a DVD whose IFO gave no runtime: the first VOB's, scaled by size
    feature_seconds = None
    if duration_ms and plan.media_file.is_file():
        selected = disc.selected_playlists() or disc.main_playlists()
        clip_size = plan.media_file.stat().st_size
        if selected and clip_size:
            feature_seconds = float(duration_ms) / 1000 * selected[0].size / clip_size
    targets = disc_frame_targets(
        disc, plan.total_images, plan.trim, feature_seconds=feature_seconds
    )
    if not targets:
        raise RuntimeError(f"No screenshots can be planned for {disc.label}")
    return backend.disc_image_generation(
        [(target.path, target.seconds) for target in targets],
        plan.output_directory,
        mediainfo,
        plan.ffmpeg_path,
        progress,
        keyframe_only=video.format == "VC-1" or bool(video.other_hdr_format),
        square_pixels=disc.disc_type is DiscType.DVD,
    )


def auto_select_screenshots(
    output_directory: Path, *, comparison: bool, maximum: int
) -> list[Path]:
    """Choose screenshots without a viewer, the way a person picking would.

    Takes evenly spaced frames across the release, up to `maximum` images (0
    means no limit), and moves them into the selected folder exactly as the
    desktop viewer does. A comparison's source and encode frames count as two
    images and are always taken together, never split.

    Returns the selected images, sorted.
    """
    groups = screenshot_groups(output_directory, comparison=comparison)
    picks = auto_picks(len(groups), comparison=comparison, maximum=maximum)
    return move_to_selected(output_directory, [groups[index] for index in picks])


def screenshot_groups(output_directory: Path, *, comparison: bool) -> list[list[Path]]:
    """The generated screenshots a selection is made from, in release order.

    One group per choice: a comparison pair's source and encode frames are one
    group, since they are never split; otherwise each image is its own.
    """
    candidates = sorted((output_directory / COMPARISON_DIR_NAME).glob("*.png"))
    if not comparison:
        return [[image] for image in candidates]
    return [
        group
        for group in comparison_pairs(candidates)
        if _PAIR_NUMBER.match(group[0].name)
    ]


def auto_picks(total: int, *, comparison: bool, maximum: int) -> list[int]:
    """Indices of the groups an automatic selection takes, out of `total`.

    `maximum` counts images (0 means no limit), two per comparison pair.
    """
    size = 2 if comparison else 1
    wanted = total if maximum <= 0 else min(total, maximum // size)
    return evenly_spaced(total, wanted)


def move_to_selected(
    output_directory: Path, groups: Iterable[Iterable[Path]]
) -> list[Path]:
    """Move `groups` into the selected folder, as the desktop viewer does.

    Returns the selected images, sorted.
    """
    selected_dir = output_directory / SELECTED_DIR_NAME
    selected_dir.mkdir(parents=True, exist_ok=True)
    selected: list[Path] = []
    for group in groups:
        for image in group:
            target = selected_dir / image.name
            image.rename(target)
            selected.append(target)
    return sorted(selected)


def restore_candidates(output_directory: Path) -> None:
    """Move anything already selected back among the candidates.

    A selection that stopped part way (a move that failed, say) would
    otherwise lose those images from the next selection.
    """
    selected_dir = output_directory / SELECTED_DIR_NAME
    if not selected_dir.is_dir():
        return
    candidates = output_directory / COMPARISON_DIR_NAME
    candidates.mkdir(parents=True, exist_ok=True)
    for image in selected_dir.glob("*.png"):
        image.rename(candidates / image.name)


GENERATED_MARKER = ".nfoforge-generated.json"
"""Written beside the images once a generation finishes: what it was asked for."""


def _plan_fingerprint(plan: ScreenshotPlan) -> dict[str, object]:
    return {
        "mode": plan.mode.name,
        "media": str(plan.media_file),
        "source": str(plan.source_file) if plan.source_file else None,
        "total": plan.total_images,
        "trim": list(plan.trim),
        "re_sync": plan.re_sync,
        "auto_accept": plan.auto_accept,
    }


def forget_generated(plan: ScreenshotPlan) -> None:
    """Drop the record of an earlier generation, before starting a new one."""
    (plan.output_directory / GENERATED_MARKER).unlink(missing_ok=True)


def mark_generated(plan: ScreenshotPlan) -> None:
    """Record that `plan`'s images are complete, so a resumed run can reuse them."""
    marker = plan.output_directory / GENERATED_MARKER
    marker.write_text(json.dumps(_plan_fingerprint(plan)), encoding="utf-8")


def already_generated(plan: ScreenshotPlan) -> bool:
    """Whether `plan`'s images were generated before and are still there.

    A run that stops at a question about its screenshots resumes in the same
    stage. Generating again would replace the very images the question was
    about (and that someone may have reviewed) with new ones nobody has seen.
    """
    marker = plan.output_directory / GENERATED_MARKER
    try:
        recorded = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if recorded != _plan_fingerprint(plan):
        return False
    return any(
        any((plan.output_directory / folder).glob("*.png"))
        for folder in (COMPARISON_DIR_NAME, SELECTED_DIR_NAME)
    )


def comparison_pairs(images: Iterable[Path]) -> list[list[Path]]:
    """Group comparison images by their pair number, in pair order.

    A name without a pair number (`01a_`, `01b_`) stays on its own, so nothing
    passed in is dropped.
    """
    by_number: dict[int, list[Path]] = {}
    unpaired: list[list[Path]] = []
    for image in images:
        match = _PAIR_NUMBER.match(image.name)
        if match:
            by_number.setdefault(int(match.group(1)), []).append(image)
        else:
            unpaired.append([image])
    return [sorted(by_number[number]) for number in sorted(by_number)] + unpaired


def evenly_spaced(total: int, count: int) -> list[int]:
    """`count` indices spread across `range(total)`, first and last included."""
    if count <= 0 or total <= 0:
        return []
    if count >= total:
        return list(range(total))
    if count == 1:
        return [total // 2]
    return [round(i * (total - 1) / (count - 1)) for i in range(count)]
