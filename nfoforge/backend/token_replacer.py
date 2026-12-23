"""NfoForge's way into the token engine (`packages/nfotokens`)."""

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.version import __version__, program_name, program_url
from nfotokens.enums import (
    ColonReplace,
    EpisodeFormat,
    MultiEpisodeStyle,
    UnfilledTokenRemoval,
)
from nfotokens.media import ImageUploadData, RenameNormalization
from nfotokens.nf_jinja2 import Jinja2TemplateEngine
from nfotokens.options import (
    Credits,
    Episode,
    Images,
    Output,
    Overrides,
    Program,
    Rules,
)
from nfotokens.replacer import TokenReplacer as _TokenReplacer
from nfotokens.settings import DynamicRangeSettings, FlatFilter
from nfotokens.tokens import TokenType

PROGRAM = Program(name=program_name, version=str(__version__), url=program_url)


class TokenReplacer(_TokenReplacer):
    """The engine with its options one by one, as NfoForge and its plugins
    have always given them, and signing as NfoForge."""

    __slots__ = ()

    def __init__(
        self,
        media_input_obj: MediaInputPayload,
        token_string: str,
        jinja_engine: Jinja2TemplateEngine | None = None,
        colon_replace: ColonReplace = ColonReplace.REPLACE_WITH_DASH,
        media_search_obj: MediaSearchPayload | None = None,
        flatten: bool | None = False,
        flat_filters: Mapping[str, FlatFilter] | None = None,
        custom_edition_info: Sequence[RenameNormalization] | None = None,
        custom_cut_names: frozenset[str] | None = None,
        file_name_mode: bool = True,
        append_suffix: bool = True,
        token_type: Iterable[TokenType] | type[TokenType] | None = None,
        unfilled_token_mode: UnfilledTokenRemoval = UnfilledTokenRemoval.KEEP,
        releasers_name: str | None = "",
        group_tag: str = "",
        override_tokens: dict[str, str] | None = None,
        user_tokens: dict[str, str] | None = None,
        edition_override: str | None = None,
        frame_size_override: str | None = None,
        title_clean_rules: list[tuple[str, str]] | None = None,
        override_title_rules: list[tuple[str, str]] | None = None,
        video_dynamic_range: DynamicRangeSettings | None = None,
        screen_shots: str | None = None,
        screen_shots_comparison: str | None = None,
        screen_shots_even_obj: Sequence[ImageUploadData] | None = None,
        screen_shots_odd_obj: Sequence[ImageUploadData] | None = None,
        screen_shots_even_str: Sequence[str] | None = None,
        screen_shots_odd_str: Sequence[str] | None = None,
        release_notes: str | None = "",
        encode_logs: str | None = "",
        dummy_screen_shots: bool = False,
        graphs: Mapping[str, str] | None = None,
        preserve_literal_formatting: bool = False,
        season_number: int | None = None,
        season_end: int | None = None,
        episode_number: int | None = None,
        episode_format: EpisodeFormat | None = None,
        multi_episode_style: MultiEpisodeStyle = MultiEpisodeStyle.RANGE,
        active_file: Path | None = None,
    ):
        """
        Takes a MediaInputPayload and outputs formatted strings based on tokens.

        Args:
            media_input_obj (MediaInputPayload): Payload containing all file information.
            token_string (str): Token string.
            jinja_engine (Optional[Jinja2TemplateEngine]): JinjaEngine class.
            colon_replace (ColonReplace): What to do with colons.
            media_search_obj (Optional[MediaSearchPayload], optional): Payload.
            flatten (Optional[bool]): Rather or not to flatten the data to a single string
            file_name_mode: bool: Returned string will be in 'x.x.ext' format (ignored if not using flatten).
              with no newlines or extra white space (used for filenames). `colon_replace` is ignored
              when this is used.
            append_suffix (bool): Whether `file_name_mode` ends the name with the input
              file's extension. Set False for a folder name, which has none: the
              extension is then neither appended nor charged against the 255-character
              budget. Ignored outside `file_name_mode`.
            token_type (Optional[Iterable[TokenType]]): Specific `TokenType`'s to use, or None for all.
            unfilled_token_mode (UnfilledTokenRemoval): What to do with unused tokens.
            eg. (TokenType, TokenType).
            releasers_name (Optional[str]): Releasers name.
            group_tag (str): The user's configured group tag, printed by
              {release_group} where no override supplies one. This is the only
              fallback that token has -- nothing here parses a filename for a
              group, so a caller that omits both emits none.
            override_tokens (Optional[dict[str, str]]): Override tokens with a supplied value regardless of logic.
            user_tokens (Optional[dict[str, str]]): User tokens (must be prefixed with usr_).
            edition_override (Optional[str]): Edition override.
            frame_size_override (Optional[str]): Frame size override.
            title_clean_rules: (Optional[list[tuple[str, str]]]: Rules to iterate and replace for 'title_clean' token.
            override_title_rules: (Optional[list[tuple[str, str]]]: Rules to iterate and replace for final title output.
            video_dynamic_range: Rules to control formatting of video dynamic range.
            screen_shots (Optional[str]): Screenshots.
            screen_shots_comparison (Optional[str]): Screenshots in comparison mode
              (raw URLs only; user must add comparison tags).
            screen_shots_even_obj (Optional[Sequence[ImageUploadData]]): Even screenshot objects in a
              list with both obj.url and obj.medium_url (both are not guaranteed).
            screen_shots_odd_obj (Optional[Sequence[ImageUploadData]]): Odd screenshot URLs in a list
              with both obj.url and obj.medium_url (both are not guaranteed).
            screen_shots_even_str (Optional[Sequence[str]]): Even screenshot URLs as strings
              (medium_url if available, else url).
            screen_shots_odd_str (Optional[Sequence[str]]): Odd screenshot URLs as strings
              (medium_url if available, else url).
            release_notes (Optional[str]): Release notes.
            encode_logs (Optional[str]): Encode logs supplied for this run.
            graphs (Optional[Mapping[str, str]]): Audio and HDR graphs, by their token.
            dummy_screen_shots (Optional[bool]): If set to True will generate some dummy screenshot data for the
              screenshot token (This overrides screen_shots if used, so only use when you have screenshot data).
            preserve_literal_formatting: Return flattened title-mode output
              without normalizing whitespace or punctuation. This is intended
              for templates whose literal text carries meaning, such as paths.
            season_number (Optional[int]): Season number.
            season_end (Optional[int]): Highest season number in a multi-season pack. When
                set and different from `season_number`, the {season_number} token renders
                a pre-padded "SS-Seend" range instead of the raw start season (e.g.
                season_number=1, season_end=5 -> "01-S05"). Ignored (single season) when
                None or equal to `season_number`.
            episode_number (Optional[int]): Episode number.
            episode_format (Optional[EpisodeFormat]): Episode format (Standard, Daily, Anime).
            multi_episode_style (MultiEpisodeStyle): How the {episode_number} token renders a
                multi-episode file's span (e.g. RANGE -> "01-03", SCENE -> "01-E03"). Ignored for
                single-episode files, whose {episode_number} stays the raw start number.
            flat_filters (Optional[Mapping[str, FlatFilter]]): Custom filters for flat mode.
                Dictionary mapping filter names to callable functions that take (value, *args) and return str.
            custom_edition_info (Optional[Sequence[RenameNormalization]]): Plugin-contributed
                entries merged with EDITION_INFO for the {edition}/{cut} tokens.
            custom_cut_names (Optional[frozenset[str]]): Plugin-contributed entry names merged
                with CUT_EDITION_NAMES -- which of `custom_edition_info` (by `.normalized`) counts
                as a Cut for the {cut} token, same as the built-in CUT_EDITION_NAMES split.
            active_file (Optional[Path]): File to use for filename and MediaInfo-derived
                tokens. When omitted, the payload's comparison media or first file is used.
        """
        super().__init__(
            media_input_obj,
            token_string,
            search=media_search_obj,
            engine=jinja_engine,
            output=Output(
                line=bool(flatten),
                file_name=file_name_mode,
                extension=append_suffix,
                colon=colon_replace,
                unfilled=unfilled_token_mode,
                literal=preserve_literal_formatting,
                token_type=token_type,
            ),
            rules=Rules(
                title_clean=title_clean_rules,
                final_title=override_title_rules,
                dynamic_range=video_dynamic_range,
                editions=custom_edition_info or (),
                cut_names=custom_cut_names or frozenset(),
                filters=flat_filters,
            ),
            overrides=Overrides(
                tokens=override_tokens,
                user_tokens=user_tokens,
                edition=edition_override,
                frame_size=frame_size_override,
            ),
            credits=Credits(
                group=group_tag,
                releaser=releasers_name,
                notes=release_notes,
                encode_logs=encode_logs,
            ),
            images=Images(
                text=screen_shots,
                comparison=screen_shots_comparison,
                even=screen_shots_even_obj,
                odd=screen_shots_odd_obj,
                even_links=screen_shots_even_str,
                odd_links=screen_shots_odd_str,
                dummy=dummy_screen_shots,
                **(graphs or {}),
            ),
            episode=Episode(
                season=season_number,
                season_end=season_end,
                number=episode_number,
                format=episode_format,
                multi_style=multi_episode_style,
            ),
            program=PROGRAM,
            active_file=active_file,
        )
