"""The choices the engine takes and the kinds of release it knows."""

from enum import Enum, IntEnum, StrEnum, auto as auto_enum
from typing import Self, override


def _missing_func[EnumType: Enum](
    cls: type[EnumType], value: object
) -> EnumType | None:
    """Helper function to check member/value for a match."""
    if value is None:
        return None

    value_str = value.lower() if isinstance(value, str) else None

    for member in cls:
        member_name = member.name.lower()
        member_value = member.value

        # compare member name (case-insensitive)
        if isinstance(value, str):
            if member_name == value_str or member_name.replace("_", " ") == value_str:
                return member

        # compare member value
        if isinstance(member_value, str) and isinstance(value, str):
            member_value_lower = member_value.lower()
            if (
                member_value_lower == value_str
                or member_value_lower.replace("_", " ") == value_str
            ):
                return member
        elif member_value == value:
            return member

    return None


class CaseInsensitiveEnum(Enum):
    """Case insensitive Enum that will attempt to match on both the value and member."""

    @classmethod
    def _missing_(cls, value: object) -> Self | None:
        """Override this method to ignore case sensitivity"""
        missing = _missing_func(cls, value)
        if missing is not None:
            return missing
        raise ValueError(f"No {cls.__name__} member with value '{value}'")


class CaseInsensitiveStrEnum(StrEnum):
    """Case insensitive StrEnum that will attempt to match on both the value and member."""

    @classmethod
    def _missing_(cls, value: object) -> Self | None:
        """Override this method to ignore case sensitivity"""
        missing = _missing_func(cls, value)
        if missing is not None:
            return missing
        raise ValueError(f"No {cls.__name__} member with value '{value}'")


class MediaType(CaseInsensitiveStrEnum):
    MOVIE = "Movie"
    SERIES = "Series"

    @classmethod
    def search_type(cls, val: str) -> "MediaType | None":
        val = str(val).lower()
        if val in ("movie", "movies"):
            return cls.MOVIE
        elif val in ("tv", "series", "show", "anime"):
            return cls.SERIES
        return None

    @classmethod
    def strict_search_type(cls, val: str) -> "MediaType":
        media_type = cls.search_type(val)
        if not media_type:
            raise ValueError("Failed to detect MediaType")
        return media_type


class EpisodeFormat(CaseInsensitiveStrEnum):
    STANDARD = "Standard"
    DAILY_DATE = "Daily / Date"
    ANIME_ABSOLUTE = "Anime / Absolute"
    DVD = "DVD"


class MultiEpisodeStyle(IntEnum):
    """Multi episode style options for series formatting"""

    EXTEND = 0
    DUPLICATE = 1
    REPEAT = 2
    SCENE = 3
    RANGE = 4
    PREFIXED_RANGE = 5

    def __str__(self) -> str:
        return self.name.replace("_", " ").title()


class QualitySelection(CaseInsensitiveStrEnum):
    """Release source, in the spelling that goes into a title or filename.

    These values are rendered directly by the `{source}` token and are the
    literal item text of the wizard's Quality combo box, so they have to read
    the way a release name reads. ``WEB_DL`` was "WEBDL" for exactly that
    reason -- it flowed straight into every generated title, and Aither, LST,
    ReelFliX and BeyondHD all require "WEB-DL".
    """

    SDTV = "SDTV"
    HDTV = "HDTV"
    DVD = "DVD"
    WEB_RIP = "WEBRip"
    WEB_DL = "WEB-DL"
    BLURAY = "BluRay"
    UHD_BLURAY = "UHD BluRay"


class ColonReplace(CaseInsensitiveEnum):
    KEEP = auto_enum()
    DELETE = auto_enum()
    REPLACE_WITH_DASH = auto_enum()
    REPLACE_WITH_SPACE_DASH = auto_enum()
    REPLACE_WITH_SPACE_DASH_SPACE = auto_enum()

    @override
    def __str__(self) -> str:
        str_map = {
            ColonReplace.KEEP: "Keep",
            ColonReplace.DELETE: "Delete",
            ColonReplace.REPLACE_WITH_DASH: "Replace with dash",
            ColonReplace.REPLACE_WITH_SPACE_DASH: "Replace with space dash",
            ColonReplace.REPLACE_WITH_SPACE_DASH_SPACE: "Replace with space dash space",
        }
        return str_map[self]


# The filename side offers three options, not five. Verified against the
# real `_sanitize_filename` path: the five members produce at most three
# distinct filenames, never more, because the space-to-period pass and the
# `\.-\.|\.-|-\.` normalisation collapse the three dash variants together.
#
# Keep and Delete do NOT collapse. They differ whenever a colon has no
# following space -- "Re:Zero" renders "Re.Zero" under Keep and "ReZero"
# under Delete -- so both survive, relabelled for what they actually do to
# a filename.
#
# The title side keeps all five and is untouched by this.
FILENAME_COLON_OPTIONS: tuple[tuple[ColonReplace, str], ...] = (
    (ColonReplace.KEEP, "Dot"),
    (ColonReplace.DELETE, "Remove"),
    (ColonReplace.REPLACE_WITH_DASH, "Dash"),
)


class UnfilledTokenRemoval(CaseInsensitiveEnum):
    KEEP = auto_enum()
    TOKEN_ONLY = auto_enum()
    ENTIRE_LINE = auto_enum()

    @override
    def __str__(self) -> str:
        str_map = {
            UnfilledTokenRemoval.KEEP: "Keep",
            UnfilledTokenRemoval.TOKEN_ONLY: "Token only",
            UnfilledTokenRemoval.ENTIRE_LINE: "Entire line",
        }
        return str_map[self]


class SharedWithType(CaseInsensitiveEnum):
    BASIC = auto_enum()
    BBCODE = auto_enum()
    HTML = auto_enum()

    @override
    def __str__(self) -> str:
        str_map = {
            SharedWithType.BASIC: "Basic",
            SharedWithType.BBCODE: "BBCODE",
            SharedWithType.HTML: "HTML",
        }
        return str_map[self]


class AudioChannels(Enum):
    """Enum class for audio channels"""

    CHANNELS_1 = 1
    CHANNELS_2 = 2
    CHANNELS_3 = 3
    CHANNELS_4 = 4
    CHANNELS_5 = 5
    CHANNELS_6 = 6
    CHANNELS_7 = 7
    CHANNELS_8 = 8
