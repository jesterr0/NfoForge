from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, make_dataclass
from functools import cache
from typing import Any, NamedTuple

from nfotokens.enums import CaseInsensitiveStrEnum

TITLE_CLEAN_REPLACE_DEF = [
    (r"", r"[unidecode]"),
    (r"&", r"and"),
    (r"'", r"[remove]"),
    (r"[^a-zA-Z0-9]", r"[space]"),
    (r"\s{2,}", r"[space]"),
]


@dataclass(frozen=True)
class TokenData:
    """Holds the data for tokens"""

    pre_token: str | None = None
    token: str | None = None
    bracket_token: str | None = None
    post_token: str | None = None
    full_match: str | None = None
    filters: tuple[str, ...] = field(default_factory=tuple)


class TokenType(NamedTuple):
    token: str
    description: str


class FileToken(TokenType):
    pass


class NfoToken(TokenType):
    pass


class TokenSelection(CaseInsensitiveStrEnum):
    FILE_TOKEN = "FileToken"  # noqa: S105 - enum value naming a token category, not a credential
    NFO_TOKEN = "NfoToken"  # noqa: S105 - enum value naming a token category, not a credential

    def get_token_obj(self) -> type[TokenType]:
        if self == TokenSelection.FILE_TOKEN:
            return FileToken
        elif self == TokenSelection.NFO_TOKEN:
            return NfoToken
        raise AttributeError("Failed to get token object")


class Tokens:
    __slots__ = ()

    # File Tokens
    EDITION = FileToken("{edition}", "Edition")
    CUT = FileToken(
        "{cut}",
        "Cut, e.g. Director's Cut/Extended/Unrated (subset of {edition})",
    )
    FRAME_SIZE = FileToken("{frame_size}", "Frame size (IMAX/Open Matte)")
    HYBRID = FileToken("{hybrid}", "HYBRID")
    LOCALIZATION = FileToken("{localization}", "Subbed/Dubbed")
    AUDIO_BITRATE = FileToken("{audio_bitrate}", "Audio bitrate (640000)")
    AUDIO_BITRATE_FORMATTED = FileToken(
        "{audio_bitrate_formatted}", "Audio bitrate formatted (640 kb/s)"
    )
    AUDIO_CHANNEL_S = FileToken("{audio_channel_s}", "Audio channels (5.1)")
    AUDIO_CHANNEL_S_I = FileToken("{audio_channel_s_i}", "Audio channels (6)")
    AUDIO_CHANNEL_S_LAYOUT = FileToken(
        "{audio_channel_s_layout}", "Audio channel layout (L R C LFE Ls Rs Lb Rb)"
    )
    AUDIO_CODEC = FileToken("{audio_codec}", "Audio codec")
    AUDIO_CODEC_NO_ATMOS = FileToken(
        "{audio_codec_no_atmos}", "Audio codec with Atmos removed (TrueHD)"
    )
    ATMOS = FileToken("{atmos}", "Returns 'Atmos' if Atmos was detected")
    AUDIO_COMMERCIAL_NAME = FileToken(
        "{audio_commercial_name}", "Audio commercial name (Dolby Digital Plus)"
    )
    AUDIO_COMPRESSION = FileToken("{audio_compression}", "Audio compression (Lossy)")
    AUDIO_FORMAT_INFO = FileToken(
        "{audio_format_info}", "Audio format info (Enhanced AC-3)"
    )
    AUDIO_LANGUAGE_1_FULL = FileToken(
        "{audio_language_1_full}", "Audio language (first track 'English')"
    )
    AUDIO_LANGUAGE_1_ISO_639_1 = FileToken(
        "{audio_language_1_iso_639_1}", "Audio language (first track 'EN')"
    )
    AUDIO_LANGUAGE_1_ISO_639_2 = FileToken(
        "{audio_language_1_iso_639_2}", "Audio language (first track 'ENG')"
    )
    AUDIO_LANGUAGE_2_ISO_639_1 = FileToken(
        "{audio_language_2_iso_639_1}", "Audio language (first two tracks EN+ES)"
    )
    AUDIO_LANGUAGE_2_ISO_639_2 = FileToken(
        "{audio_language_2_iso_639_2}", "Audio languages (first two tracks ENG+SPA)"
    )
    AUDIO_LANGUAGE_ALL_ISO_639_1 = FileToken(
        "{audio_language_all_iso_639_1}",
        "All audio languages (all tracks EN+ES+etc..)",
    )
    AUDIO_LANGUAGE_ALL_ISO_639_2 = FileToken(
        "{audio_language_all_iso_639_2}",
        "All audio languages (all tracks ENG+SPA+etc..)",
    )
    AUDIO_LANGUAGE_ALL_FULL = FileToken(
        "{audio_language_all_full}",
        "All audio languages (all tracks English Spanish..)",
    )
    AUDIO_LANGUAGE_DUAL = FileToken(
        "{audio_language_dual}",
        "Audio language ('Dual Audio' will be returned if there are 2 or more tracks with unique languages)",
    )
    AUDIO_LANGUAGE_MULTI = FileToken(
        "{audio_language_multi}",
        "Audio languages ('Multi' will be returned if there are 3 or more tracks with unique languages)",
    )
    AUDIO_SAMPLE_RATE = FileToken("{audio_sample_rate}", "Audio sample rate (48.0 kHz)")
    VIDEO_3D = FileToken("{video_3d}", "Video 3D")
    VIDEO_BIT_DEPTH_SPACE = FileToken(
        "{video_bit_depth_space}", "Video bit depth (8 Bit)"
    )
    VIDEO_BIT_DEPTH_DASH = FileToken(
        "{video_bit_depth_dash}", "Video bit depth (8-Bit)"
    )
    VIDEO_CODEC = FileToken("{video_codec}", "Video codec")
    VIDEO_DYNAMIC_RANGE = FileToken(
        "{video_dynamic_range}", "Video dynamic range (HDR/SDR)"
    )
    VIDEO_DYNAMIC_RANGE_TYPE = FileToken(
        "{video_dynamic_range_type}",
        "Video dynamic range type (DV, DV HDR, HDR, HDR10Plus, HLG, PQ)",
    )
    VIDEO_DYNAMIC_RANGE_TYPE_INC_SDR = FileToken(
        "{video_dynamic_range_type_inc_sdr}",
        "Video dynamic range type (DV, DV HDR, HDR, HDR10Plus, HLG, PQ and SDR)",
    )
    VIDEO_DYNAMIC_RANGE_TYPE_INC_SDR_OVER_1080 = FileToken(
        "{video_dynamic_range_type_inc_sdr_over_1080}",
        "Video dynamic range type (DV, DV HDR, HDR, HDR10Plus, HLG, PQ), plus SDR only above 1080p",
    )
    DV_PROFILE = FileToken("{dv_profile}", "Dolby Vision profile (7.6, 8.1, 5)")
    DV_LAYERS = FileToken(
        "{dv_layers}", "Dolby Vision layers (BL+FEL+RPU, BL+MEL+RPU, BL+RPU)"
    )
    DV_BASE_LAYER = FileToken(
        "{dv_base_layer}",
        "What the Dolby Vision base layer is by itself (HDR10/HLG/SDR), blank for profile 5",
    )
    DV_ENHANCEMENT_LAYER = FileToken(
        "{dv_enhancement_layer}",
        "Type of the Dolby Vision enhancement layer (FEL/MEL), blank without one",
    )
    DV_CM_VERSION = FileToken(
        "{dv_cm_version}", "Dolby Vision content mapping version (2.9/4.0)"
    )
    DV_TARGET_DISPLAYS = NfoToken(
        "{dv_target_displays}",
        "Displays the Dolby Vision trims are for (100-nit / 600-nit / 1000-nit)",
    )
    HDR_FORMAT = NfoToken("{hdr_format}", "HDR formats in full, as MediaInfo has them")
    MAX_CLL = NfoToken("{max_cll}", "Maximum content light level in cd/m2 (1015)")
    MAX_FALL = NfoToken(
        "{max_fall}", "Maximum frame-average light level in cd/m2 (214)"
    )
    MASTERING_DISPLAY_LUMINANCE = NfoToken(
        "{mastering_display_luminance}",
        "Mastering display luminance (min: 0.0001 cd/m2, max: 1000 cd/m2)",
    )
    MASTERING_DISPLAY_PRIMARIES = NfoToken(
        "{mastering_display_primaries}",
        "Mastering display color primaries (Display P3/BT.2020)",
    )
    VIDEO_FORMAT = FileToken("{video_format}", "Video format (AVC/HEVC/MPEG Video)")
    FILE_VIDEO_HEIGHT = FileToken("{video_height}", "Video height (1040)")
    VIDEO_LANGUAGE_FULL = FileToken("{video_language_full}", "Video language (English)")
    VIDEO_LANGUAGE_ISO_639_1 = FileToken(
        "{video_language_iso_639_1}", "Video language (EN)"
    )
    VIDEO_LANGUAGE_ISO_639_2 = FileToken(
        "{video_language_iso_639_2}", "Video language (ENG)"
    )
    FILE_VIDEO_WIDTH = FileToken("{video_width}", "Video width (1920)")
    TITLE = FileToken(
        "{title}", "Title parsed from media databases with minimal formatting"
    )
    TITLE_CLEAN = FileToken("{title_clean}", "Clean title parsed from media databases")
    TITLE_EXACT = FileToken(
        "{title_exact}",
        "Title parsed from media databases with no modifications",
    )
    PLOT = NfoToken(
        "{plot}", "Plot/overview text (already follows the selected TMDB language)"
    )
    IMDB_ID = FileToken("{imdb_id}", "IMDb ID")
    IMDB_URL = NfoToken(
        "{imdb_url}", "Full IMDb URL (https://www.imdb.com/title/tt.../)"
    )
    ORIGINAL_TITLE = FileToken("{original_title}", "Original title")
    ORIGINAL_TITLE_FALLBACK_TITLE = FileToken(
        "{original_title_fallback_title}",
        "Original title (fallback to {title})",
    )
    ORIGINAL_TITLE_FALLBACK_TITLE_CLEAN = FileToken(
        "{original_title_fallback_title_clean}",
        "Original title (fallback to {title_clean})",
    )
    TMDB_ID = FileToken("{tmdb_id}", "TMDB ID")
    TMDB_URL = NfoToken(
        "{tmdb_url}",
        "Full TMDB URL, /movie/ or /tv/ path depending on media type",
    )
    TVDB_ID = FileToken("{tvdb_id}", "TVDB ID")
    MAL_ID = FileToken("{mal_id}", "MAL ID")
    ORIGINAL_FILENAME = FileToken("{original_filename}", "Original filename")
    ORIGINAL_LANGUAGE = FileToken("{original_language}", "Original language (English)")
    ORIGINAL_LANGUAGE_ISO_639_1 = FileToken(
        "{original_language_iso_639_1}",
        "Original language (EN)",
    )
    ORIGINAL_LANGUAGE_ISO_639_2 = FileToken(
        "{original_language_iso_639_2}",
        "Original language (ENG)",
    )
    RELEASE_GROUP = FileToken(
        "{release_group}",
        "Release group (from Settings > General, or the release's names)",
    )
    RELEASE_DATE = FileToken("{release_date}", "Release date (movies - UTC)")
    RELEASERS_NAME = FileToken("{releasers_name}", "Releaser's name (Anonymous)")
    RELEASE_YEAR = FileToken("{release_year}", "Release year")
    RELEASE_YEAR_PARENTHESES = FileToken(
        "{release_year_parentheses}", "Release year with parentheses"
    )
    RE_RELEASE = FileToken("{re_release}", "Repack/Proper")
    RESOLUTION = FileToken("{resolution}", "Resolution (1080p)")
    REMUX = FileToken("{remux}", "REMUX")
    SOURCE = FileToken(
        "{source}", "Source media (BluRay/DVD; Blu-ray/UHD Blu-ray for a full disc)"
    )
    # full disc FileTokens
    REGION = FileToken("{region}", "Disc region (USA/GBR/EUR), full discs only")
    DISTRIBUTOR = FileToken(
        "{distributor}", "Disc distributor (Criterion), full discs only"
    )
    DISC_SIZE = FileToken(
        "{disc_size}", "Disc size class (BD25/BD50/BD66/BD100/DVD5/DVD9)"
    )
    DVD_STANDARD = FileToken("{dvd_standard}", "DVD video standard (PAL/NTSC)")
    STREAMING_SERVICE = FileToken(
        "{streaming_service}",
        "Streaming service abbreviation, web sources only (NF/AMZN/ATVP)",
    )
    # series exclusive FileTokens
    AIR_DATE = FileToken("{air_date}", "Air date (series first aired - UTC)")
    SEASON_NUMBER = FileToken("{season_number}", "Season number (1, 2, 3, etc.)")
    EPISODE_AIR_DATE = FileToken("{episode_air_date}", "Episode air date (UTC)")
    EPISODE_NUMBER = FileToken("{episode_number}", "Episode number (1, 2, 3, etc.)")
    EPISODE_NUMBER_ABSOLUTE = FileToken(
        "{episode_number_absolute}", "Absolute episode number (1, 2, 3, etc.)"
    )
    END_EPISODE_NUMBER = FileToken(
        "{end_episode_number}",
        "End episode number for a multi-episode file (blank for single episodes).",
    )
    EPISODE_TITLE = FileToken(
        "{episode_title}",
        "Episode title parsed from media databases with minimal formatting",
    )
    EPISODE_TITLE_CLEAN = FileToken(
        "{episode_title_clean}", "Clean title parsed from media databases"
    )
    EPISODE_TITLE_EXACT = FileToken(
        "{episode_title_exact}",
        "Title parsed from media databases with no modifications",
    )

    # NFO Tokens
    MEDIA_TYPE = NfoToken("{media_type}", "Media type (Movie/Series)")
    IS_ANIME = NfoToken("{is_anime}", "Returns 'Anime' if the release is anime")
    CHAPTER_TYPE = NfoToken(
        "{chapter_type}", "Chapter type (Named / Numbered (1 - 10) / Tagged)"
    )
    FORMAT_PROFILE = NfoToken("{format_profile}", "Format Profile (Main@L4)")
    MEDIA_FILE = NfoToken("{media_file}", "Media filename with extension")
    MEDIA_FILE_NO_EXT = NfoToken(
        "{media_file_no_ext}", "Media filename without extension"
    )
    SOURCE_FILE = NfoToken("{source_file}", "Source filename with extension")
    SOURCE_FILE_NO_EXT = NfoToken(
        "{source_file_no_ext}", "Source filename without extension"
    )
    MEDIA_INFO = NfoToken("{media_info}", "Mediainfo output with filepath cleansed")
    # full disc NfoTokens
    BDINFO_SUMMARY = NfoToken(
        "{bdinfo_summary}", "BDInfo quick summary of the selected playlist (Blu-ray)"
    )
    BDINFO_FULL = NfoToken(
        "{bdinfo_full}", "Full BDInfo report of the selected playlist (Blu-ray)"
    )
    DVD_IFO_MEDIAINFO = NfoToken(
        "{dvd_ifo_mediainfo}", "MediaInfo of the main title set's IFO (DVD)"
    )
    DVD_VOB_MEDIAINFO = NfoToken(
        "{dvd_vob_mediainfo}", "MediaInfo of the main title set's first VOB (DVD)"
    )
    MEDIA_INFO_SHORT = NfoToken(
        "{media_info_short}", "Shortened Mediainfo output with filepath cleansed"
    )
    VIDEO_BIT_RATE = NfoToken(
        "{video_bit_rate}", "Average video bit-rate in kbps (9975 kbps)"
    )
    VIDEO_BIT_RATE_NUM_ONLY = NfoToken(
        "{video_bit_rate_num_only}",
        "Average video bit-rate in kbps, numbers only (9975)",
    )
    RELEASE_NOTES = NfoToken(
        "{release_notes}",
        "Special token that is optionally applied for each job process",
    )
    ENCODE_LOGS = NfoToken(
        "{encode_logs}",
        "Encode logs supplied by plugins or edited during pre-upload review",
    )
    REPACK = NfoToken("{repack}", "Returns 'REPACK' if repack was detected")
    REPACK_N = NfoToken("{repack_n}", "Repack and repack number if exists (REPACK2)")
    REPACK_REASON = NfoToken("{repack_reason}", "Reason for REPACK if provided")
    SCREEN_SHOTS = NfoToken("{screen_shots}", "Screenshots")
    SCREEN_SHOTS_COMPARISON = NfoToken(
        "{screen_shots_comparison}",
        "Screenshots in comparison mode (raw URLs only; user must add comparison tags)",
    )
    SCREEN_SHOTS_EVEN_OJB = NfoToken(
        "{screen_shots_even_obj}",
        "Even screenshot objects in a list with both obj.url and obj.medium_url (both are not guaranteed)",
    )
    SCREEN_SHOTS_ODD_OBJ = NfoToken(
        "{screen_shots_odd_obj}",
        "Odd screenshot URLs in a list with both obj.url and obj.medium_url (both are not guaranteed)",
    )
    SCREEN_SHOTS_EVEN_STR = NfoToken(
        "{screen_shots_even_str}",
        "Even screenshot URLs as strings (medium_url if available, else url)",
    )
    SCREEN_SHOTS_ODD_STR = NfoToken(
        "{screen_shots_odd_str}",
        "Odd screenshot URLs as strings (medium_url if available, else url)",
    )
    AUDIO_SPECTRUM = NfoToken(
        "{audio_spectrum}",
        "Picture of the frequencies in the first audio track, uploaded with the "
        "screenshots; only made when a template has it",
    )
    DV_GRAPH = NfoToken(
        "{dv_graph}",
        "Picture of the brightness Dolby Vision gives each frame, for HEVC video that "
        "has it (needs dovi_tool)",
    )
    HDR10PLUS_GRAPH = NfoToken(
        "{hdr10plus_graph}",
        "Picture of the brightness HDR10+ gives each frame, for HEVC video that has it "
        "(needs hdr10plus_tool)",
    )
    FILE_SIZE_BYTES = NfoToken("{file_size_bytes}", "File size in bytes (8469985859)")
    FILE_SIZE = NfoToken("{file_size}", "File size (7.89 GiB)")
    DURATION_MILLISECONDS = NfoToken(
        "{duration_milliseconds}", "Duration in milliseconds (8469985859)"
    )
    DURATION_SHORT = NfoToken("{duration_short}", "Duration (2 h 14 min)")
    DURATION_LONG = NfoToken("{duration_long}", "Duration (2 h 14 min 34 s 65 ms)")
    DURATION_DETAILED = NfoToken("{duration_detailed}", "Duration (02:14:34.065)")
    VIDEO_WIDTH = NfoToken("{video_width}", "Video width (1920)")
    VIDEO_HEIGHT = NfoToken("{video_height}", "Video height (1080)")
    ASPECT_RATIO = NfoToken("{aspect_ratio}", "Aspect ratio (2.40:1)")
    VIDEO_FRAME_RATE = NfoToken("{video_frame_rate}", "FPS (23.976)")
    SUBTITLE_S = NfoToken("{subtitle_s}", "English, French, ...")
    PROPER = NfoToken("{proper}", "Returns 'PROPER' if proper was detected")
    PROPER_N = NfoToken("{proper_n}", "Proper and proper number if exists (PROPER2)")
    PROPER_REASON = NfoToken("{proper_reason}", "Reason for PROPER if provided")
    # series exclusive NfoToken
    EPISODE_MEDIAINFO = NfoToken(
        "{episode_mediainfo}", "Synopsis of all episodes mediainfo"
    )
    EPISODE_METADATA = NfoToken(
        "{episode_metadata}", "Synopsis of all episodes metadata"
    )
    EPISODE_METADATA_MEDIAINFO = NfoToken(
        "{episode_metadata_mediainfo}",
        "Synopsis of all episodes metadata + mediainfo",
    )
    # Series-wide totals from TMDB/TVDB, NOT counts of what this release
    # contains -- a five-season pack and one episode of it render the same
    # value. Spelled out because "total seasons" reads like a pack count.
    TOTAL_SEASONS = NfoToken(
        "{total_seasons}", "Total seasons the series has (not in this release)"
    )
    TOTAL_EPISODES = NfoToken(
        "{total_episodes}", "Total episodes the series has (not in this release)"
    )

    # nfo forge specific tokens
    PROGRAM_INFO = NfoToken("{program_info}", "Program and version")
    SHARED_WITH = NfoToken("{shared_with}", "Shared with NfoForge and its version")
    SHARED_WITH_BBCODE = NfoToken(
        "{shared_with_bbcode}", "Shared with NfoForge and its version (hyperlink)"
    )
    SHARED_WITH_HTML = NfoToken(
        "{shared_with_html}", "Shared with NfoForge and its version (hyperlink)"
    )

    @classmethod
    def get_token_objects(
        cls, token_type: Iterable[TokenType] | type[TokenType] | None = None
    ) -> set[TokenType]:
        """Returns a set of token objects based on the specified token type"""
        token_types = [FileToken, NfoToken] if token_type is None else [token_type]
        return {
            getattr(cls, attr)
            for attr in dir(cls)
            for ttype in token_types
            if isinstance(
                getattr(cls, attr), ttype if isinstance(ttype, type) else type(ttype)
            )
        }

    @staticmethod
    def get_tokens(
        token_type: Iterable[TokenType] | type[TokenType] | None = None,
    ) -> set[str]:
        """Returns a set of tokens without the brackets based on the specified token type"""
        if token_type is None or isinstance(token_type, type):
            return set(_token_names(token_type))
        return {token.token[1:-1] for token in Tokens.get_token_objects(token_type)}

    @staticmethod
    def generate_token_dataclass(
        token_type: Iterable[TokenType] | type[TokenType] | None = None,
    ) -> Any:
        """This dynamically creates a data class for the tokens above"""
        return _token_class(frozenset(Tokens.get_tokens(token_type)))()


@cache
def _token_names(token_type: type[TokenType] | None) -> frozenset[str]:
    return frozenset(
        token.token[1:-1] for token in Tokens.get_token_objects(token_type)
    )


@cache
def _token_class(names: frozenset[str]) -> type:
    return make_dataclass(
        cls_name="TokenInfo",
        fields=[(name, str | None, field(default=None)) for name in names],
        namespace={"get_dict": lambda self: asdict(self)},
    )
