from collections.abc import Generator, Mapping
from contextlib import contextmanager
from os import PathLike
from pathlib import Path
import re
from threading import Lock
from typing import Any

from pymediainfo import MediaInfo, Track

_ONE_AT_A_TIME = Lock()


def parse_media_info(path: PathLike[str], **options: Any) -> Any:
    """`MediaInfo.parse`, never two at once.

    libmediainfo keeps the options of a read for the whole process. Another read
    at the same time with a different `output` changes the form this one comes
    back in, mostly without an error.
    """
    with _ONE_AT_A_TIME:
        return MediaInfo.parse(path, **options)


def calculate_avg_bitrate(mi_track: Track) -> int | None:
    if mi_track.stream_size and mi_track.duration:
        avg_bitrate = round(
            (float(mi_track.stream_size) / 1000)
            / ((float(mi_track.duration) / 60000) * 0.0075)
            / 1000
        )
        return avg_bitrate
    return None


def calculate_avg_video_bit_rate(mi_object: MediaInfo | None) -> int | None:
    mi_bit_rate = None
    if mi_object:
        video_track = mi_object.video_tracks[0]
        general_track = mi_object.general_tracks[0]

        # calculate average video bitrate
        if video_track.stream_size and video_track.duration:
            mi_bit_rate = round(
                (float(video_track.stream_size) / 1000)
                / ((float(video_track.duration) / 60000) * 0.0075)
                / 1000
            )

        # if one of the above metrics is missing attempt to calculate it roughly
        # with the general track info
        elif general_track.file_size and general_track.duration:
            mi_bit_rate = round(
                (float(general_track.file_size) / 1000)
                / ((float(general_track.duration) / 60000) * 0.0075)
                / 1000
                * 0.88
            )
    return mi_bit_rate


_FULL_MI_STR_CACHE: dict[Path, str] = {}
"""Media path -> the plain-text MediaInfo dump trackers are sent.

A resumed job stores this dump alongside its OLDXML precisely so the media
never has to be parsed again. The text form comes out of libmediainfo's own
formatter and cannot be rebuilt from a `MediaInfo` object, so unlike everything
else it has to be carried rather than derived. Keyed by resolved path so the
many places that construct `MinimalMediaInfo` from a bare path pick it up
without every one of them having to thread the cached value through.
"""


_MI_OBJ_CACHE: dict[Path, MediaInfo] = {}
"""Media path -> the parsed `MediaInfo` object a saved job restored.

`get_minimal_mi_str` builds its output from tracks rather than from
libmediainfo's formatter, so unlike `get_full_mi_str` it needs the *object*,
not a stored dump. A restored job already has that object; without somewhere to
put it, `{media_info_short}` would be the one token still parsing the media
file -- the file a source-less run does not have. Keyed the same way as
`_FULL_MI_STR_CACHE` so both are found from a bare path.
"""


def cache_full_mi_str(file_input: PathLike[str], text: str) -> None:
    """Register a previously captured MediaInfo text dump for a media file."""
    if text and text.strip():
        _FULL_MI_STR_CACHE[_cache_key(Path(file_input))] = text


def clear_full_mi_str_cache() -> None:
    """Drop every cached dump (a new run must not inherit a stale one)."""
    _FULL_MI_STR_CACHE.clear()


def cache_mediainfo_obj(file_input: PathLike[str], mi: MediaInfo) -> None:
    """Register a restored `MediaInfo` object for a media file."""
    if isinstance(mi, MediaInfo):
        _MI_OBJ_CACHE[_cache_key(Path(file_input))] = mi


def clear_mediainfo_obj_cache() -> None:
    """Drop every cached object (a new run must not inherit a stale one)."""
    _MI_OBJ_CACHE.clear()


def clear_restored_mediainfo() -> None:
    """Drop everything a previously loaded job left cached.

    Both caches are filled from the same place (`codec._restore_mediainfo`) and
    are stale under exactly the same condition, so they are cleared through one
    call rather than leaving a future caller to remember there are two.
    """
    clear_full_mi_str_cache()
    clear_mediainfo_obj_cache()


_PLANNED_NAMES: dict[Path, Path] = {}
"""Where a file will be once it is renamed -> where it is now."""


@contextmanager
def planned_mediainfo_names(names: Mapping[Path, Path]) -> Generator[None]:
    """Let MediaInfo be asked for by names the files do not have yet.

    `names` is each planned path and the file it is for. The text is that
    file's, with its name as it will be.
    """
    _PLANNED_NAMES.update((_cache_key(new), old) for new, old in names.items())
    try:
        yield
    finally:
        for new in names:
            _PLANNED_NAMES.pop(_cache_key(new), None)


def _cache_key(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path


class MinimalMediaInfo:
    def __init__(self, file_input: PathLike[str]) -> None:
        self.file_input = Path(file_input)
        self.planned_name: Path | None = None
        actual = _PLANNED_NAMES.get(_cache_key(self.file_input))
        if actual is not None:
            self.file_input, self.planned_name = actual, self.file_input

    def get_full_mi_str(self, cleansed: bool = False) -> str:
        cached = _FULL_MI_STR_CACHE.get(_cache_key(self.file_input))
        mi_str = (
            cached
            if cached is not None
            else str(
                parse_media_info(
                    self.file_input,
                    full=False,
                    output="",
                    legacy_stream_display=True,
                )
            )
        )
        if self.planned_name is not None:
            mi_str = re.sub(
                r"^(Complete name\s+: ).*?(\r?)$",
                lambda line: f"{line[1]}{self.planned_name}{line[2]}",
                mi_str,
                count=1,
                flags=re.MULTILINE,
            )
        return self.cleanse_mi(mi_str) if cleansed else mi_str

    def get_minimal_mi_str(self) -> str:
        """Mocks MediaInfo's normal output with stripped down information"""
        LENGTH = 41
        mi_str = ""
        cached = _MI_OBJ_CACHE.get(_cache_key(self.file_input))
        media_info_obj = (
            cached
            if cached is not None
            else parse_media_info(self.file_input, legacy_stream_display=True)
        )

        if not isinstance(media_info_obj, MediaInfo):
            raise TypeError("Should be of type 'MediaInfo'")

        for track in media_info_obj.general_tracks:
            if track.track_type == "General":
                mi_str = mi_str + "General\n"
                if track.file_name_extension:
                    name = (
                        self.planned_name.name
                        if self.planned_name is not None
                        else track.file_name_extension
                    )
                    mi_str = mi_str + "Complete name".ljust(LENGTH, " ") + f": {name}\n"
                if track.other_file_size:
                    mi_str = (
                        mi_str
                        + "File size".ljust(LENGTH, " ")
                        + f": {track.other_file_size[0]}\n"
                    )
                if track.other_duration:
                    mi_str = (
                        mi_str
                        + "Duration".ljust(LENGTH, " ")
                        + f": {track.other_duration[0]}\n"
                    )
                if track.other_overall_bit_rate_mode:
                    mi_str = (
                        mi_str
                        + "Overall bit rate mode".ljust(LENGTH, " ")
                        + f": {track.other_overall_bit_rate_mode[0]}\n"
                    )
                if track.other_overall_bit_rate:
                    mi_str = (
                        mi_str
                        + "Overall bit rate".ljust(LENGTH, " ")
                        + f": {track.other_overall_bit_rate[0]}\n"
                    )
                if track.other_frame_rate:
                    mi_str = (
                        mi_str
                        + "Frame rate".ljust(LENGTH, " ")
                        + f": {track.other_frame_rate[0]}\n"
                    )
                mi_str = mi_str + "\n"

        for track in media_info_obj.video_tracks:
            mi_str = mi_str + "Video\n"
            if track.track_id:
                mi_str = mi_str + "ID".ljust(LENGTH, " ") + f": {track.track_id}\n"
            if track.format:
                mi_str = mi_str + "Format".ljust(LENGTH, " ") + f": {track.format}\n"
            if track.format_profile:
                mi_str = (
                    mi_str
                    + "Format profile".ljust(LENGTH, " ")
                    + f": {track.format_profile}\n"
                )
            if track.other_hdr_format:
                mi_str = (
                    mi_str
                    + "HDR format".ljust(LENGTH, " ")
                    + f": {track.other_hdr_format[0]}\n"
                )
            if track.other_duration:
                mi_str = (
                    mi_str
                    + "Duration".ljust(LENGTH, " ")
                    + f": {track.other_duration[0]}\n"
                )
            if track.other_bit_rate:
                mi_str = (
                    mi_str
                    + "Bit rate".ljust(LENGTH, " ")
                    + f": {track.other_bit_rate[0]}\n"
                )
            if track.other_width:
                mi_str = (
                    mi_str + "Width".ljust(LENGTH, " ") + f": {track.other_width[0]}\n"
                )
            if track.other_height:
                mi_str = (
                    mi_str
                    + "Height".ljust(LENGTH, " ")
                    + f": {track.other_height[0]}\n"
                )
            if track.other_display_aspect_ratio:
                mi_str = (
                    mi_str
                    + "Display aspect ratio".ljust(LENGTH, " ")
                    + f": {track.other_display_aspect_ratio[0]}\n"
                )
            if track.other_frame_rate:
                mi_str = (
                    mi_str
                    + "Frame rate".ljust(LENGTH, " ")
                    + f": {track.other_frame_rate[0]}\n"
                )
            if track.color_space:
                mi_str = (
                    mi_str
                    + "Color space".ljust(LENGTH, " ")
                    + f": {track.color_space}\n"
                )
            if track.chroma_subsampling:
                mi_str = (
                    mi_str
                    + "Chroma subsampling".ljust(LENGTH, " ")
                    + f": {track.chroma_subsampling}\n"
                )
            if track.other_bit_depth:
                mi_str = (
                    mi_str
                    + "Bit depth".ljust(LENGTH, " ")
                    + f": {track.other_bit_depth[0]}\n"
                )
            mi_str = mi_str + "\n"

        for idx, track in enumerate(media_info_obj.audio_tracks, start=1):
            mi_str = mi_str + f"Audio #{idx}\n"
            if track.track_id:
                mi_str = mi_str + "ID".ljust(LENGTH, " ") + f": {track.track_id}\n"
            if track.commercial_name:
                mi_str = (
                    mi_str
                    + "Commercial name".ljust(LENGTH, " ")
                    + f": {track.commercial_name}\n"
                )
            if track.codec_id:
                mi_str = (
                    mi_str + "Codec ID".ljust(LENGTH, " ") + f": {track.codec_id}\n"
                )
            if track.other_bit_rate:
                mi_str = (
                    mi_str
                    + "Bit rate".ljust(LENGTH, " ")
                    + f": {track.other_bit_rate[0]}\n"
                )
            if track.other_channel_s:
                mi_str = (
                    mi_str
                    + "Channel(s)".ljust(LENGTH, " ")
                    + f": {track.other_channel_s[0]}\n"
                )
            if track.channel_layout:
                mi_str = (
                    mi_str
                    + "ChannelLayout_Original".ljust(LENGTH, " ")
                    + f": {track.channel_layout}\n"
                )
            if track.other_sampling_rate:
                mi_str = (
                    mi_str
                    + "Sampling rate".ljust(LENGTH, " ")
                    + f": {track.other_sampling_rate[0]}\n"
                )
            if track.other_bit_depth:
                mi_str = (
                    mi_str
                    + "Bit depth".ljust(LENGTH, " ")
                    + f": {track.other_bit_depth[0]}\n"
                )
            if track.other_language:
                mi_str = (
                    mi_str
                    + "Language".ljust(LENGTH, " ")
                    + f": {track.other_language[0]}\n"
                )
            mi_str = mi_str + "\n"

        for idx, track in enumerate(media_info_obj.text_tracks, start=1):
            mi_str = mi_str + f"Text #{idx}\n"
            if track.track_id:
                mi_str = mi_str + "ID".ljust(LENGTH, " ") + f": {track.track_id}\n"
            if track.format:
                mi_str = mi_str + "Format".ljust(LENGTH, " ") + f": {track.format}\n"
            if track.other_language:
                mi_str = (
                    mi_str
                    + "Language".ljust(LENGTH, " ")
                    + f": {track.other_language[0]}\n"
                )
            if track.title:
                mi_str = mi_str + "Title".ljust(LENGTH, " ") + f": {track.title}\n"
            mi_str = mi_str + "\n"

        for track in media_info_obj.menu_tracks:
            mi_str = mi_str + "Menu\n"
            track_data = track.to_data()
            end_key_index = list(track_data.keys()).index("chapters_pos_end")
            if end_key_index:
                chapters = {
                    key: value
                    for key, value in list(track_data.items())[end_key_index + 1 :]
                }
                for key, value in chapters.items():
                    mi_str = mi_str + str(key).ljust(LENGTH, " ") + f": {value}\n"
            mi_str = mi_str + "\n"

        mi_str = "\n".join(mi_str.splitlines())
        return mi_str

    @staticmethod
    def cleanse_mi(mi: str) -> str:
        """cleanse media-info string removing Unique ID and full path name"""
        # removing non unix style \r\n to cross platform \n
        mi = "\n".join(mi.splitlines())
        search = re.search(r"Complete\sname\s+?:\s(.+?)\n", mi, flags=re.MULTILINE)
        if search:
            file_name = Path(search.group(1))
            mi = mi.replace(search.group(1).strip(), file_name.name)
        else:
            raise ValueError("Failed to strip full 'Complete name' from MediaInfo")
        return mi
