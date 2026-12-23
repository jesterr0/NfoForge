"""What a name or template is filled in from: the release's files."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple

from pymediainfo import MediaInfo

from nfotokens.disc.model import Disc
from nfotokens.enums import EpisodeFormat, MediaType


class ImageUploadData(NamedTuple):
    url: str | None
    medium_url: str | None


class RenameNormalization(NamedTuple):
    normalized: str
    re_gex: tuple[str, ...]


class ComparisonPair(NamedTuple):
    source: Path
    media: Path
    script: Path | None


@dataclass(slots=True)
class MediaAnalysisCache:
    """Cache derived media facts for one :class:`MediaInput`.

    The cache keeps the ``MediaInfo`` object alongside each value. That makes
    the object-identity key safe if a payload replaces a media object during a
    run and Python later reuses the old object's id.
    """

    _resolution: dict[tuple[int, bool], tuple[MediaInfo, str]] = field(
        default_factory=dict
    )

    def get_resolution(self, media_info: MediaInfo, remove_scan: bool) -> str | None:
        key = (id(media_info), remove_scan)
        cached = self._resolution.get(key)
        if cached is None:
            return None

        if cached[0] is not media_info:
            self._resolution.pop(key, None)
            return None

        return cached[1]

    def set_resolution(
        self, media_info: MediaInfo, remove_scan: bool, resolution: str
    ) -> None:
        self._resolution[(id(media_info), remove_scan)] = (media_info, resolution)

    def clear(self) -> None:
        """Discard all derived values before a payload is reused."""
        self._resolution.clear()


@dataclass(slots=True)
class MediaInput:
    """A release's files and what is known about them."""

    # the file or folder that was picked
    input_path: Path | None = None
    media_type: MediaType | None = None
    file_list: list[Path] = field(default_factory=list)  # all relevant files found
    file_list_mediainfo: dict[Path, MediaInfo] = field(default_factory=dict)
    # "file" or "directory", for a release whose paths may be gone. Paths remain
    # useful as names (title parsing and MediaInfo keys), but this must not be
    # read again with ``Path.is_dir()`` then.
    input_kind: str | None = None
    comparison_pair: ComparisonPair | None = None

    # A full-disc release (Blu-ray / DVD folder). When set, `file_list` holds
    # only the disc's primary media file -- the one clip MediaInfo and
    # screenshots work on -- and the release is named after `input_path`, never
    # after that clip. A list, because a release can be a set of discs.
    discs: list[Disc] = field(default_factory=list)

    # which episodes each file holds: season, episode, episode_end, ...
    series_episode_map: dict[Path, dict[str, Any]] | None = None
    series_episode_format: EpisodeFormat = EpisodeFormat.STANDARD

    # Derived facts are scoped to this object so every renderer that sees the
    # same media input naturally shares them without passing a cache around.
    analysis_cache: MediaAnalysisCache = field(
        default_factory=MediaAnalysisCache,
        init=False,
        repr=False,
        compare=False,
    )

    def get_first_file(self, raise_error: bool = False) -> Path | None:
        """Get the first file from file_list.

        Returns None on any error or when no files are available.
        """
        try:
            if self.file_list:
                return self.file_list[0]
        except Exception:
            if raise_error:
                raise
        return None

    def is_disc(self) -> bool:
        """Whether the release is a full disc rather than loose media files."""
        return bool(self.discs)

    def primary_media_file(self) -> Path | None:
        """The file that stands for the release where one file is needed.

        For a disc this is the selected playlist's main clip, not whichever
        clip happens to sort first.
        """
        if self.discs:
            return self.discs[0].primary_media_file()
        return self.get_first_file()

    def release_name_path(self) -> Path | None:
        """The path the release's name is read from.

        A disc's clips are called `00001.m2ts` or `VTS_01_1.VOB`; everything
        the name can say about the release is on the disc's folder.
        """
        if self.discs:
            return self.input_path
        return self.get_first_file() or self.input_path

    def release_name(self) -> str:
        """`release_name_path` as text, without a file's extension.

        A disc folder's name is kept whole: "Movie.2020.BluRay" has no
        extension. A disc image's `.iso` is one.
        """
        path = self.release_name_path()
        if not path:
            return ""
        if self.discs and not self.discs[0].is_image:
            return path.name
        return path.stem

    def input_is_directory(self) -> bool:
        """Return the saved input kind without requiring the path to exist."""
        if self.input_kind in {"file", "directory"}:
            return self.input_kind == "directory"
        return bool(self.input_path and self.input_path.is_dir())
