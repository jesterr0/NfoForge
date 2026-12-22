from pathlib import Path
from unittest.mock import Mock

from pymediainfo import MediaInfo
import pytest

from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.utils.example_parsed_series_data import (
    EXAMPLE_MEDIA_INPUT_PAYLOAD,
    EXAMPLE_MEDIAINFO_OBJ,
    EXAMPLE_SEARCH_PAYLOAD,
)
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.multi_episode_style import MultiEpisodeStyle
from nfoforge.enums.series import EpisodeFormat
from nfoforge.enums.token_replacer import ColonReplace, UnfilledTokenRemoval
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.media_search import MediaSearchPayload
from nfotokens.nf_jinja2 import Jinja2TemplateEngine
from nfotokens.tokens import FileToken, TokenData


def _td() -> TokenData:
    # bare TokenData() has pre_token/post_token = None, which
    # _optional_user_input happily f-string-interpolates as the literal
    # string "None" around the value; tests asserting exact output need the
    # empty-string variant instead.
    return TokenData(pre_token="", post_token="")


def _media_info(width: int, height: int) -> MediaInfo:
    return MediaInfo(
        f"""<Mediainfo><File>
        <track type="General"><Duration>60000</Duration><File_size>1000</File_size></track>
        <track type="Video"><Width>{width}</Width><Height>{height}</Height><Scan_type>Progressive</Scan_type><Frame_rate>24.000</Frame_rate><Format>AVC</Format></track>
        <track type="Audio"><Format>AC-3</Format><Channel_s>2</Channel_s><Language>en</Language></track>
        </File></Mediainfo>"""
    )


def test_active_file_drives_file_specific_tokens_in_series_pack() -> None:
    first_file = Path("Show.S01E01.1080p.WEB-DL.DDP5.1.H.264-GRP.mkv")
    second_file = Path("Show.S01E02.REPACK.720p.WEB-DL.DD2.0.H.264-OTHER.mkv")
    payload = MediaInputPayload(
        input_path=Path("Show.S01"),
        media_type=MediaType.SERIES,
        file_list=[first_file, second_file],
        file_list_mediainfo={
            first_file: _media_info(1920, 1080),
            second_file: _media_info(1280, 720),
        },
    )

    def render(active_file: Path) -> str | None:
        return TokenReplacer(
            media_input_obj=payload,
            media_search_obj=MediaSearchPayload(media_type=MediaType.SERIES),
            # {re_release} is a claim now, detected pack-wide in stage 1 and
            # supplied as an override, so it no longer varies per file.
            # {release_group} is not file-specific at all any more -- it is
            # the user's own group tag, one per release, so a pack of files
            # from different groups still carries whichever one they chose.
            # The rest still resolve from whichever file is active.
            token_string="{resolution}|{original_filename}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
            colon_replace=ColonReplace.REPLACE_WITH_DASH,
            flatten=True,
            file_name_mode=False,
            token_type=FileToken,
            unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
            season_number=1,
            active_file=active_file,
        ).get_output()

    assert render(first_file) == f"1080p|{first_file.stem}"
    assert render(second_file) == f"720p|{second_file.stem}"


def test_tmdb_url_token_uses_the_tv_path_for_a_series() -> None:
    output = TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string="{{ tmdb_url }}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        jinja_engine=Jinja2TemplateEngine(),
    ).get_output()

    assert output == f"https://www.themoviedb.org/tv/{EXAMPLE_SEARCH_PAYLOAD.tmdb_id}/"


def _series_replacer(token: str) -> TokenReplacer:
    file_path = Path("Show.S01E02.mkv")
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 1,
                    "episode": 2,
                    "episode_name": "Selected Order Title",
                    "episode_data": {
                        "seasonNumber": 1,
                        "number": 2,
                        "absoluteNumber": 22,
                        "name": "Selected Order Title",
                        "aired": "2024-02-03",
                    },
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tvdb_data={
                "firstAired": "2019-04-01",
                "episodes": [
                    {
                        "seasonNumber": 1,
                        "number": 2,
                        "absoluteNumber": 2,
                        "name": "Default Order Title",
                        "aired": "2020-01-02",
                    }
                ],
            },
        ),
        token_string=token,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=2,
    )


def _series_search_replacer(
    tmdb_data: dict | None = None, tvdb_data: dict | None = None
) -> TokenReplacer:
    file_path = Path("Show.S01E02.mkv")
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tmdb_data=tmdb_data,
            tvdb_data=tvdb_data,
        ),
        token_string="",
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=2,
    )


def _series_replacer_from_example(token: str) -> TokenReplacer:
    """Mirrors the series-management settings preview's TokenReplacer call
    (`_update_example` in
    desktop/nfoforge_desktop/stacked_windows/settings/series_management.py):
    EXAMPLE_MEDIA_INPUT_PAYLOAD/EXAMPLE_SEARCH_PAYLOAD, season 1 episode 1,
    flattened, no jinja engine, and no series_episode_map beyond the one
    baked into the fixture itself."""
    return TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string=token,
        jinja_engine=None,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=1,
    )


def test_example_series_payload_renders_episode_tokens() -> None:
    # Regression test for the series-management settings preview: it feeds
    # EXAMPLE_SEARCH_PAYLOAD/EXAMPLE_MEDIA_INPUT_PAYLOAD into TokenReplacer
    # with no live series_episode_map lookups beyond the fixture's own, so
    # every episode-derived token must resolve to a non-empty value straight
    # from the fixture data. Previously tvdb_data nested everything under a
    # "series" key that production never produces, so these all rendered
    # blank.
    replacer = _series_replacer_from_example("{episode_title} {air_date}")

    assert replacer._episode_title(_td()) == "Some episode name 1"
    assert replacer._air_date(_td()) == "2013-12-02"

    output = replacer.get_output()
    assert output == "Some episode name 1 2013-12-02"


def _series_replacer_with_special() -> TokenReplacer:
    file_path = Path("Show.S00E05.mkv")
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 0,
                    "episode": 5,
                    "episode_name": "Special Episode",
                    "episode_data": {
                        "seasonNumber": 0,
                        "number": 5,
                        "name": "Special Episode",
                        "aired": "2024-05-01",
                    },
                }
            },
        ),
        media_search_obj=MediaSearchPayload(media_type=MediaType.SERIES),
        token_string="{episode_metadata}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=0,
        episode_number=5,
    )


def test_episode_metadata_includes_season_zero_label() -> None:
    replacer = _series_replacer_with_special()
    out = replacer._episode_metadata(token_data=TokenData())

    assert "Season 00" in out
    assert "Episode 05" in out


def test_episode_tokens_prefer_selected_series_mapping() -> None:
    output = _series_replacer(
        "{episode_title_exact} {episode_air_date} {episode_number_absolute}"
    ).get_output()

    assert output == "Selected Order Title 2024-02-03 22"


def _ordering_replacer(
    token: str, episode_order_type_id: object = 4, episode: int = 2
) -> TokenReplacer:
    """A series whose DVD ordering disagrees with the flat aired list.

    The same (season, episode) pair names a different episode in each,
    which is the only situation where honouring the recorded ordering is
    observable. The mapping row carries no ``episode_data``, forcing the
    TVDB lookup rather than reading the payload straight off the row.
    """
    file_path = Path("Show.S01E02.mkv")
    mapping: dict[str, object] = {
        "season": 1,
        "episode": episode,
        "episode_name": "",
    }
    if episode_order_type_id is not None:
        mapping["episode_order_type_id"] = episode_order_type_id
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={file_path: mapping},
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tvdb_data={
                "episodes": [
                    {
                        "seasonNumber": 1,
                        "number": 2,
                        "absoluteNumber": 2,
                        "name": "Aired Order Episode",
                        "aired": "2020-01-02",
                    }
                ],
                "episodes_by_type": {
                    0: {
                        "type_name": "Aired Order",
                        "type": "official",
                        "episodes": [
                            {
                                "seasonNumber": 1,
                                "number": 2,
                                "absoluteNumber": 2,
                                "name": "Aired Order Episode",
                                "aired": "2020-01-02",
                            }
                        ],
                    },
                    4: {
                        "type_name": "DVD Order",
                        "type": "dvd",
                        "episodes": [
                            {
                                "seasonNumber": 1,
                                "number": 2,
                                "absoluteNumber": 9,
                                "name": "DVD Order Episode",
                                "aired": "2020-06-06",
                            }
                        ],
                    },
                },
            },
        ),
        token_string=token,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=episode,
    )


def test_episode_lookup_uses_the_ordering_the_row_recorded() -> None:
    assert _ordering_replacer("{episode_title}").get_output() == "DVD Order Episode"


def test_episode_lookup_falls_back_to_the_flat_list_without_a_recorded_ordering() -> (
    None
):
    # Every mapping row written before the ordering field existed. Absent
    # must keep meaning the flat list, or every saved job changes output.
    replacer = _ordering_replacer("{episode_title}", episode_order_type_id=None)

    assert replacer.get_output() == "Aired Order Episode"


def test_episode_lookup_accepts_a_string_ordering_key_from_a_saved_job() -> None:
    # tvdb_data is persisted through json.dumps, which turns the int keys of
    # episodes_by_type into strings, while the mapping row's id stays an int.
    # A saved job must not silently fall back to the aired list.
    replacer = _ordering_replacer("{episode_title}")
    tvdb_data = replacer.media_search_obj.tvdb_data
    assert tvdb_data is not None
    tvdb_data["episodes_by_type"] = {
        str(key): value for key, value in tvdb_data["episodes_by_type"].items()
    }

    assert replacer.get_output() == "DVD Order Episode"


def test_episode_lookup_cache_does_not_leak_across_orderings() -> None:
    # The cache was keyed [season][episode]. Two lookups for the same pair
    # under different orderings must return the two different episodes, not
    # whichever was asked for first.
    replacer = _ordering_replacer("{episode_title}")

    dvd = replacer._get_tvdb_episode_dict(1, 2, 4)
    aired = replacer._get_tvdb_episode_dict(1, 2, 0)
    dvd_again = replacer._get_tvdb_episode_dict(1, 2, 4)

    assert dvd is not None and dvd["name"] == "DVD Order Episode"
    assert aired is not None and aired["name"] == "Aired Order Episode"
    assert dvd_again is not None and dvd_again["name"] == "DVD Order Episode"


def _series_replacer_with_episode_name(name: str | None) -> TokenReplacer:
    """Selected-mapping episode data with a caller-supplied ``name``, so
    episode-title placeholder handling can be exercised directly without
    needing a TVDB fallback lookup."""
    file_path = Path("Show.S01E02.mkv")
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 1,
                    "episode": 2,
                    "episode_name": name,
                    "episode_data": {
                        "seasonNumber": 1,
                        "number": 2,
                        "name": name,
                        "aired": "2024-02-03",
                    },
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            # _verify_series_info() short-circuits to "" when tvdb_data is
            # falsy; the selected mapping above still takes priority over
            # this in _get_selected_episode_data, so its content is unused.
            tvdb_data={"firstAired": "2019-01-01"},
        ),
        token_string="",
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=2,
    )


@pytest.mark.parametrize("placeholder_name", ["TBA", "tba", "Episode 12", "Episode12"])
def test_episode_title_tokens_blank_tvdb_placeholder_names(
    placeholder_name: str,
) -> None:
    # TVDB commonly returns placeholder episode names like "TBA" or
    # "Episode 12" for just-aired or unlisted-title episodes; these should
    # render as empty rather than landing in output verbatim.
    replacer = _series_replacer_with_episode_name(placeholder_name)

    assert replacer._episode_title(_td()) == ""
    assert replacer._episode_title_clean(_td()) == ""
    assert replacer._episode_title_exact(_td()) == ""


@pytest.mark.parametrize(
    "real_name", ["The Beginning", "Episode of Care", "TBA Confidential"]
)
def test_episode_title_tokens_keep_titles_resembling_placeholders(
    real_name: str,
) -> None:
    # Real titles that merely resemble the placeholder patterns (extra
    # words, no anchoring match) must not be blanked.
    replacer = _series_replacer_with_episode_name(real_name)

    assert replacer._episode_title(_td()) == real_name
    assert replacer._episode_title_clean(_td()) == real_name
    assert replacer._episode_title_exact(_td()) == real_name


def test_episode_title_tokens_none_name_stays_empty_no_crash() -> None:
    # A manually-mapped episode with no TVDB match synthesizes
    # episode_data["name"] = None; that must stay empty, not crash.
    replacer = _series_replacer_with_episode_name(None)

    assert replacer._episode_title(_td()) == ""
    assert replacer._episode_title_clean(_td()) == ""
    assert replacer._episode_title_exact(_td()) == ""


def test_episode_title_exact_keeps_the_title_exactly() -> None:
    """The token grid has three tiers, and this one is "no formatting".

    It used to strip `[:\\/<>?*"|]`, which is tier-1 behaviour under a
    tier-3 name -- the one cell where the episode family did not mirror
    {title_exact}. The colon mattered most: stripping it inside the handler
    meant the configured colon rule, which runs later over the whole
    string, never saw it. A tracker set to keep colons kept them in film
    titles and lost them in episode titles.
    """
    name = 'Who Are You: Part 1/2 <"*|>'
    replacer = _series_replacer_with_episode_name(name)

    assert replacer._episode_title_exact(_td()) == name


def test_episode_title_exact_matches_title_exact_on_the_same_string() -> None:
    # The equivalence this restores, asserted directly rather than by
    # spelling out the character class twice.
    name = 'Cafe: Who Are You?/Part "2"'
    replacer = _series_replacer_with_episode_name(name)
    replacer.media_search_obj.title = name

    assert replacer._episode_title_exact(_td()) == replacer._title_exact(_td())


def test_episode_title_exact_preserves_non_ascii() -> None:
    # `_title_formatting_standard` also unidecodes; the exact variant must not,
    # or it stops being exact.
    replacer = _series_replacer_with_episode_name("Kimi no Na wa。")

    assert "。" in replacer._episode_title_exact(_td())


def test_the_other_two_episode_title_tiers_are_unchanged() -> None:
    # Only the exact tier moves. The standard tier still strips and
    # unidecodes, and the clean tier still answers to the configured rules.
    replacer = _series_replacer_with_episode_name("Who Are You: Part 1/2")

    assert replacer._episode_title(_td()) == "Who Are You Part 1 2"
    assert replacer._episode_title_clean(_td()) == "Who Are You: Part 1/2"


@pytest.mark.parametrize(
    "episode_name",
    [
        "Who Are You?",
        "Face/Off",
        "Chapter 1: The Beginning",
        'The "Best" Episode',
        "A|B<C>D*E",
        "Back\\Slash",
    ],
)
def test_a_raw_episode_title_does_not_change_any_filename(episode_name: str) -> None:
    """The whole change is title-side. Filenames are sanitised downstream.

    `_INVALID_FILENAME_CHARS` covers the same characters the token used to
    strip, and the two routes converge: the token route substituted a space
    then dotted it, the sanitiser substitutes a dot directly, and the
    `\\.{2,}` collapse plus `strip(". -")` land both on the same string.
    """
    file_path = Path("Show.S01E01.mkv")
    output = TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 1,
                    "episode": 1,
                    "episode_name": episode_name,
                    "episode_data": {
                        "seasonNumber": 1,
                        "number": 1,
                        "name": episode_name,
                    },
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            title="Show",
            tvdb_data={
                "episodes": [{"seasonNumber": 1, "number": 1, "name": episode_name}]
            },
        ),
        token_string=(  # noqa: S106 - NFO template token string used as test fixture data, not a credential
            "{title_clean}.S{season_number|zfill(2)}E{episode_number|zfill(2)}."
            "{episode_title_exact}.1080p.BluRay.x264-GRP"
        ),
        colon_replace=ColonReplace.KEEP,
        flatten=True,
        file_name_mode=True,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=1,
    ).get_output()

    assert output is not None
    for character in ':\\/<>?*"|':
        assert character not in output, character


_SPAN_START_PAYLOAD: dict[str, object] = {
    "seasonNumber": 1,
    "number": 1,
    "absoluteNumber": 1,
    "name": "Pilot",
    "aired": "2024-01-01",
}


def _span_replacer(
    token: str,
    *,
    file_name_mode: bool = False,
    episodes: list[dict[str, object]] | None = None,
    start_payload: dict[str, object] | None = None,
    episode_end: int = 3,
    mapping: dict[str, object] | None = None,
    override_tokens: dict[str, str] | None = None,
) -> TokenReplacer:
    """A file covering S01E01-E03, mapped to episode 1 with a real title.

    ``episodes`` is the flat TVDB list. The start episode is read straight
    off the mapping row, so this list only matters for the *end* of the
    span: the row keys on the start episode, so no row matches the end and
    it resolves through the TVDB fallback exactly as it does in the app.
    """
    file_path = Path("Show.S01E01-E03.mkv")
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: mapping
                if mapping is not None
                else {
                    "season": 1,
                    "episode": 1,
                    "episode_end": episode_end,
                    "episode_name": "Pilot",
                    "episode_data": (
                        start_payload
                        if start_payload is not None
                        else dict(_SPAN_START_PAYLOAD)
                    ),
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tvdb_data={
                "episodes": (
                    episodes if episodes is not None else [dict(_SPAN_START_PAYLOAD)]
                )
            },
        ),
        token_string=token,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=file_name_mode,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=1,
        override_tokens=override_tokens,
    )


@pytest.mark.parametrize(
    "token",
    ["{episode_title}", "{episode_title_clean}", "{episode_title_exact}"],
)
def test_episode_title_tokens_blank_for_a_multi_episode_span(token: str) -> None:
    # A file covering S01E01-E03 has no single episode title. Naming it
    # after episode 1 asserts that one episode's title describes all three.
    # Here episodes 2 and 3 are absent from the TVDB list entirely, so
    # there is no shared title to fall back on either.
    assert _span_replacer(token).get_output() == ""


@pytest.mark.parametrize(
    "token",
    ["{episode_title}", "{episode_title_clean}", "{episode_title_exact}"],
)
@pytest.mark.parametrize(
    ("file_name_mode", "expected"),
    [(False, "Show S01E01-03 1080p"), (True, "Show.S01E01-03.1080p.mkv")],
)
def test_multi_episode_span_drops_the_title_from_a_whole_template(
    token: str, file_name_mode: bool, expected: str
) -> None:
    # Both output modes, because the handlers are shared: file_name_mode
    # selects only the final formatting stage, not token resolution.
    #
    # A whole template rather than the bare token: in file_name_mode a name
    # that resolves to nothing at all is rejected and get_output() returns
    # None, so a bare-token assertion would pass without proving the
    # surrounding components survived. This asserts the designator still
    # renders E01-03 and no stray separator is left where the title was.
    output = _span_replacer(
        f"Show S{{season_number|zfill(2)}}E{{episode_number|zfill(2)}} {token} 1080p",
        file_name_mode=file_name_mode,
    ).get_output()

    assert output == expected


@pytest.mark.parametrize(
    "token",
    ["{episode_title}", "{episode_title_clean}", "{episode_title_exact}"],
)
def test_episode_title_tokens_keep_the_title_for_a_single_episode(
    token: str,
) -> None:
    # The guard for the span check: a normal single-episode file is
    # untouched. _series_replacer maps S01E02 with no episode_end.
    assert _series_replacer(token).get_output() == "Selected Order Title"


@pytest.mark.parametrize(
    "token",
    ["{episode_title}", "{episode_title_clean}", "{episode_title_exact}"],
)
def test_episode_title_tokens_stay_blank_for_a_season_pack(token: str) -> None:
    # Already correct today and must not regress while adding the span
    # check: _verify_series_info needs an episode number and a pack has none.
    file_path = Path("Show.S01.mkv")
    replacer = TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tvdb_data={"episodes": [{"seasonNumber": 1, "number": 1, "name": "Pilot"}]},
        ),
        token_string=token,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
    )

    assert replacer.get_output() == ""


def test_span_predicate_is_shared_by_episode_number_and_episode_title() -> None:
    # episode_end present but not greater than the start is not a span.
    # Both the designator and the title must agree, which is what makes
    # extracting the predicate worth doing: a fixture that renders the raw
    # start number must also render the title.
    replacer = _multi_episode_replacer(
        "{episode_number}|{episode_title}",
        MultiEpisodeStyle.RANGE,
        episode=2,
        episode_end=2,
    )

    assert replacer.get_output() == "2|Multi Episode"


def test_span_episode_list_is_derived_for_a_row_without_one() -> None:
    # Every saved job written before the list existed. The old code could
    # only produce contiguous spans -- it kept the first and last of a
    # sorted list -- so deriving the range is exact, not a guess.
    replacer = _span_replacer("{episode_number}")

    assert replacer._span_episode_list(1, 1) == [1, 2, 3]


def test_span_episode_list_prefers_a_stored_non_contiguous_list() -> None:
    # S01E01E05 is the shape a derived range gets wrong: it implies five
    # episodes where the file holds two.
    replacer = _span_replacer("{episode_number}", episode_end=5)
    mapping = next(iter(replacer.media_input_obj.series_episode_map.values()))
    mapping["episode_list"] = [1, 5]

    assert replacer._span_episode_list(1, 1) == [1, 5]


def test_span_episode_list_is_one_episode_when_the_file_covers_one() -> None:
    # _series_replacer maps S01E02 with no episode_end. The list must still
    # answer, so callers never special-case the single-episode file.
    replacer = _series_replacer("{episode_number}")

    assert replacer._span_episode_list(1, 2) == [2]


@pytest.mark.parametrize("placeholder_name", ["TBA", "Episode 12"])
def test_episode_metadata_omits_tvdb_placeholder_name(placeholder_name: str) -> None:
    # {episode_metadata} must not leak a TVDB placeholder episode name into
    # the NFO body, consistent with the episode-title tokens' handling.
    replacer = _series_replacer_with_episode_name(placeholder_name)
    out = replacer._episode_metadata(token_data=TokenData())

    assert placeholder_name not in out
    assert "Season 01 Episode 02" in out


def test_episode_metadata_includes_real_episode_name() -> None:
    replacer = _series_replacer_with_episode_name("The Beginning")
    out = replacer._episode_metadata(token_data=TokenData())

    assert "The Beginning" in out


@pytest.mark.parametrize("placeholder_name", ["TBA", "Episode 12"])
def test_episode_metadata_mediainfo_omits_tvdb_placeholder_name(
    placeholder_name: str,
) -> None:
    replacer = _series_replacer_with_episode_name(placeholder_name)
    out = replacer._episode_metadata_mediainfo(token_data=TokenData())

    assert placeholder_name not in out
    assert "Season 01 Episode 02" in out


def test_episode_metadata_mediainfo_includes_real_episode_name() -> None:
    replacer = _series_replacer_with_episode_name("The Beginning")
    out = replacer._episode_metadata_mediainfo(token_data=TokenData())

    assert "The Beginning" in out


@pytest.mark.parametrize("placeholder_name", ["TBA", "Episode 12"])
def test_get_metadata_synopsis_omits_tvdb_placeholder_name(
    placeholder_name: str,
) -> None:
    # get_metadata_synopsis is not wired to a {...} token yet (planned,
    # unwired), so it's exercised by calling the method directly.
    replacer = _series_replacer_with_episode_name(placeholder_name)
    out = replacer.get_metadata_synopsis()

    assert placeholder_name not in out
    assert "Season 01 Episode 02" in out


def test_get_metadata_synopsis_includes_real_episode_name() -> None:
    replacer = _series_replacer_with_episode_name("The Beginning")
    out = replacer.get_metadata_synopsis()

    assert "The Beginning" in out


def test_episode_number_absolute_falls_back_when_tvdb_value_is_zero() -> None:
    # TVDB commonly stores absoluteNumber: 0 for non-anime episodes; that
    # should be treated as "no absolute number" and fall back to the
    # season-relative episode number instead of rendering "0"/"000".
    file_path = Path("Show.S02E05.mkv")
    replacer = TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 2,
                    "episode": 5,
                    "episode_name": "Non-Anime Episode",
                    "episode_data": {
                        "seasonNumber": 2,
                        "number": 5,
                        "absoluteNumber": 0,
                        "name": "Non-Anime Episode",
                        "aired": "2024-05-01",
                    },
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tvdb_data={
                "episodes": [
                    {
                        "seasonNumber": 2,
                        "number": 5,
                        "absoluteNumber": 0,
                        "name": "Non-Anime Episode",
                        "aired": "2024-05-01",
                    }
                ]
            },
        ),
        token_string="{episode_number_absolute}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=2,
        episode_number=5,
    )

    assert replacer.get_output() == "5"


def test_end_episode_number_renders_range_end_for_multi_episode_file() -> None:
    file_path = Path("Show.S01E02E03.mkv")
    replacer = TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 1,
                    "episode": 2,
                    "episode_end": 3,
                    "episode_name": "Multi Episode",
                    "episode_data": {
                        "seasonNumber": 1,
                        "number": 2,
                        "name": "Multi Episode",
                        "aired": "2024-02-03",
                    },
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            tvdb_data={"episodes": []},
        ),
        token_string="{end_episode_number}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=2,
    )

    assert replacer.get_output() == "3"


def test_end_episode_number_blank_for_single_episode() -> None:
    output = _series_replacer("{end_episode_number}").get_output()

    assert output == ""


_SAME_DAY_END: list[dict[str, object]] = [
    {
        "seasonNumber": 1,
        "number": 3,
        "absoluteNumber": 3,
        "name": "Part Three",
        "aired": "2024-01-01",
    }
]
_LATER_END: list[dict[str, object]] = [
    {
        "seasonNumber": 1,
        "number": 3,
        "absoluteNumber": 3,
        "name": "Part Three",
        "aired": "2024-01-15",
    }
]


def test_air_date_survives_a_span_whose_episodes_aired_together() -> None:
    # A two- or three-parter broadcast in one block: every episode in the
    # file aired that day, so the date does describe the whole file. Daily
    # templates carry no SxxExx at all, so blanking here would leave a name
    # with no episode identifier in it.
    output = _span_replacer("{episode_air_date}", episodes=_SAME_DAY_END).get_output()

    assert output == "2024-01-01"


def test_air_date_blanks_for_a_span_whose_episodes_aired_apart() -> None:
    output = _span_replacer("{episode_air_date}", episodes=_LATER_END).get_output()

    assert output == ""


def test_air_date_blanks_when_the_end_episode_is_missing_from_tvdb() -> None:
    # Cannot prove the dates match, so the date cannot be asserted of the
    # whole file.
    output = _span_replacer("{episode_air_date}", episodes=[]).get_output()

    assert output == ""


@pytest.mark.parametrize("absent", ["", None])
def test_air_date_blanks_rather_than_matching_two_absent_dates(
    absent: str | None,
) -> None:
    # Two synthesized payloads spell "no date" differently -- "" from the
    # episode_name-only branch, None from the mapper's manual edit path.
    # Comparing them directly calls two absent dates a match and keeps the
    # start value. That is harmless only because `_optional_user_input`
    # blanks anything falsy; this pins the outcome so a later change that
    # substitutes a placeholder for an absent date cannot leak it into a
    # name through the same-day branch.
    output = _span_replacer(
        "{episode_air_date}",
        episodes=[
            {
                "seasonNumber": 1,
                "number": 3,
                "name": "Part Three",
                "aired": absent,
            }
        ],
        start_payload={
            "seasonNumber": 1,
            "number": 1,
            "name": "Part One",
            "aired": absent,
        },
    ).get_output()

    assert output == ""


def test_absolute_number_renders_the_span() -> None:
    # An identifier, so a span is more informative than the first episode's
    # number and never leaves a file unnumbered. Padded to 3 so a template's
    # own |zfill(3) is a no-op on the composite.
    output = _span_replacer(
        "{episode_number_absolute}", episodes=_SAME_DAY_END
    ).get_output()

    assert output == "001-003"


def test_absolute_number_single_episode_is_unchanged_and_still_pads() -> None:
    # The guard: a single episode keeps the raw unpadded number so the
    # template's own filter still pads it.
    assert _series_replacer("{episode_number_absolute}").get_output() == "22"
    assert _series_replacer("{episode_number_absolute|zfill(3)}").get_output() == "022"


def test_absolute_number_falls_back_to_episode_numbers_for_both_ends() -> None:
    # The end episode has no absoluteNumber, so mixing sources would render
    # "001-03". Both components come from the same place or neither does.
    output = _span_replacer(
        "{episode_number_absolute}",
        episodes=[{"seasonNumber": 1, "number": 3, "name": "Part Three", "aired": ""}],
    ).get_output()

    assert output == "01-03"


def test_absolute_number_rejects_a_span_length_that_does_not_match() -> None:
    # An end absolute number inconsistent with the span -- what an ordering
    # mismatch or a TVDB gap produces. "001-047" is wrong and plausible,
    # which is worse than a duplicated designator.
    output = _span_replacer(
        "{episode_number_absolute}",
        episodes=[
            {
                "seasonNumber": 1,
                "number": 3,
                "absoluteNumber": 47,
                "name": "Part Three",
                "aired": "2024-01-01",
            }
        ],
    ).get_output()

    assert output == "01-03"


def _multi_episode_replacer(
    token: str,
    multi_episode_style: MultiEpisodeStyle,
    episode: int = 1,
    episode_end: int = 3,
    season: int = 1,
    episode_list: list[int] | None = None,
) -> TokenReplacer:
    file_path = Path("Show.S01E01-E03.mkv")
    mapping: dict[str, object] = {
        "season": season,
        "episode": episode,
        "episode_end": episode_end,
        "episode_name": "Multi Episode",
    }
    # Left absent by default, so the common fixture exercises the derived
    # list a row written before the field existed still gets.
    if episode_list is not None:
        mapping["episode_list"] = episode_list
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={file_path: mapping},
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES, tvdb_data={"episodes": []}
        ),
        token_string=token,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=season,
        episode_number=episode,
        multi_episode_style=multi_episode_style,
    )


@pytest.mark.parametrize(
    ("style", "expected"),
    [
        # Four styles expand: they name every episode in the file.
        (MultiEpisodeStyle.EXTEND, "01-02-03"),
        (MultiEpisodeStyle.DUPLICATE, "01.S01E02.S01E03"),
        (MultiEpisodeStyle.REPEAT, "01E02E03"),
        (MultiEpisodeStyle.SCENE, "01-E02-E03"),
        # Two render a range from the ends alone.
        (MultiEpisodeStyle.RANGE, "01-03"),
        (MultiEpisodeStyle.PREFIXED_RANGE, "01-E03"),
    ],
)
def test_episode_number_renders_multi_episode_designator_per_style(
    style: MultiEpisodeStyle, expected: str
) -> None:
    output = _multi_episode_replacer("{episode_number}", style).get_output()

    assert output == expected


@pytest.mark.parametrize(
    ("style", "expected"),
    [
        (MultiEpisodeStyle.EXTEND, "01-02"),
        (MultiEpisodeStyle.DUPLICATE, "01.S01E02"),
        (MultiEpisodeStyle.REPEAT, "01E02"),
        (MultiEpisodeStyle.SCENE, "01-E02"),
        (MultiEpisodeStyle.RANGE, "01-02"),
        (MultiEpisodeStyle.PREFIXED_RANGE, "01-E02"),
    ],
)
def test_two_episode_spans_render_per_style(
    style: MultiEpisodeStyle, expected: str
) -> None:
    # At two episodes Extend and Range agree, and the styles that differ do
    # so on the separator alone. Worth pinning: two is the common case and
    # the one where a wrong implementation still looks plausible.
    output = _multi_episode_replacer(
        "{episode_number}", style, episode_end=2
    ).get_output()

    assert output == expected


def test_a_non_contiguous_span_names_only_the_episodes_it_holds() -> None:
    # The reason the list is stored rather than derived. "S01E01E05" holds
    # two episodes; a derived range would claim five.
    output = _multi_episode_replacer(
        "{episode_number}",
        MultiEpisodeStyle.REPEAT,
        episode_end=5,
        episode_list=[1, 5],
    ).get_output()

    assert output == "01E05"


def test_style_labels_name_the_output_each_one_produces() -> None:
    # The combo labels come from the member names, and the four expand
    # styles used to collapse onto the two range ones -- so picking "Scene"
    # gave Prefixed Range's output. Now that both halves exist, the label a
    # user picks and the shape they get have to stay tied together.
    assert [str(style) for style in MultiEpisodeStyle] == [
        "Extend",
        "Duplicate",
        "Repeat",
        "Scene",
        "Range",
        "Prefixed Range",
    ]


def test_a_non_contiguous_range_style_still_reads_from_the_ends() -> None:
    # Range says "first through last" and cannot say which of the episodes
    # between are present, so the stored list does not change it.
    output = _multi_episode_replacer(
        "{episode_number}",
        MultiEpisodeStyle.RANGE,
        episode_end=5,
        episode_list=[1, 5],
    ).get_output()

    assert output == "01-05"


def test_episode_number_single_episode_unchanged_raw_number() -> None:
    # single episode (no episode_end key in the mapping): {episode_number}
    # must render exactly as it did before this feature existed -- the raw
    # start number, unpadded, regardless of the configured MultiEpisodeStyle.
    file_path = Path("Show.S01E01.mkv")
    replacer = TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={
                file_path: {
                    "season": 1,
                    "episode": 1,
                    "episode_name": "Single Episode",
                }
            },
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES, tvdb_data={"episodes": []}
        ),
        token_string="{episode_number}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=1,
        episode_number=1,
        multi_episode_style=MultiEpisodeStyle.SCENE,
    )

    assert replacer.get_output() == "1"


def test_episode_number_single_episode_still_honors_template_zfill() -> None:
    # single-episode file rendered through a template's own |zfill(2) filter
    # (mirrors the default series token) must still just zero-pad the raw
    # number -- unaffected by the multi-episode styling path.
    output = _multi_episode_replacer(
        "S{season_number|zfill(2)}E{episode_number|zfill(2)}",
        MultiEpisodeStyle.RANGE,
        episode=1,
        episode_end=1,
    ).get_output()

    assert output == "S01E01"


def test_optional_prefix_does_not_consume_the_zfill_filter() -> None:
    """The shipped Aither/LST tokens write the "E" as an optional prefix, not
    as a literal, so it disappears on a season pack.

    Filters used to run after that prefix was already glued on, so zfill(2)
    was handed "E2" -- two characters, so it padded nothing -- and every
    single-episode upload to those trackers shipped as "S01E2". The test above
    missed it by using a literal "E" instead of the ``:opt=`` form.
    """
    padded = _multi_episode_replacer(
        "S{season_number|zfill(2)}{:opt=E:episode_number|zfill(2)}",
        MultiEpisodeStyle.RANGE,
        episode=2,
        episode_end=2,
    ).get_output()

    assert padded == "S01E02"


def test_optional_prefix_is_not_itself_filtered() -> None:
    """A filter describes the token's value; the optional string is a literal
    the user typed and must survive it unchanged."""
    output = _multi_episode_replacer(
        "{:opt=ep :episode_number|upper}",
        MultiEpisodeStyle.RANGE,
        episode=2,
        episode_end=2,
    ).get_output()

    assert output == "ep 2"


def test_episode_number_range_style_end_to_end_template() -> None:
    # end-to-end proof using the shape of the default standard episode token
    # ("S{season_number|zfill(2)}E{episode_number|zfill(2)}"): a RANGE-styled
    # multi-episode file must render "S01E01-03", not drop the range end.
    output = _multi_episode_replacer(
        "S{season_number|zfill(2)}E{episode_number|zfill(2)}",
        MultiEpisodeStyle.RANGE,
    ).get_output()

    assert output == "S01E01-03"


def _season_replacer(
    token: str,
    season: int = 1,
    season_end: int | None = 5,
) -> TokenReplacer:
    file_path = Path("Show.S01.mkv")
    return TokenReplacer(
        media_input_obj=MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
        ),
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES, tvdb_data={"episodes": []}
        ),
        token_string=token,
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        season_number=season,
        season_end=season_end,
    )


def test_season_number_renders_multi_season_pack_range() -> None:
    output = _season_replacer("{season_number}", season=1, season_end=5).get_output()

    assert output == "01-S05"


def test_season_number_end_to_end_template_renders_multi_season_range() -> None:
    # end-to-end proof using the shape of the default series tokens
    # ("S{season_number|zfill(2)}"): a complete-series pack (season 1 through
    # 5) must render "S01-S05", not collapse to just the lowest season.
    output = _season_replacer(
        "S{season_number|zfill(2)}", season=1, season_end=5
    ).get_output()

    assert output == "S01-S05"


@pytest.mark.parametrize("season_end", [None, 1])
def test_season_number_single_season_unchanged(season_end: int | None) -> None:
    # single season (season_end is None, or equals season_number): the raw
    # season number renders unchanged, exactly as it did before this feature.
    output = _season_replacer(
        "{season_number}", season=1, season_end=season_end
    ).get_output()

    assert output == "1"


@pytest.mark.parametrize("season_end", [None, 1])
def test_season_number_single_season_template_zfill_unchanged(
    season_end: int | None,
) -> None:
    output = _season_replacer(
        "S{season_number|zfill(2)}", season=1, season_end=season_end
    ).get_output()

    assert output == "S01"


def test_season_number_season_zero_special_still_renders() -> None:
    # season 0 (specials) is a valid season number, not falsy/absent; a
    # single-season specials pack must still render "0", not blank out due to
    # a truthiness check.
    output = _season_replacer("{season_number}", season=0, season_end=None).get_output()

    assert output == "0"


def test_season_number_season_zero_multi_season_pack_range() -> None:
    # season 0 is a valid start of a range too (explicit comparisons, not
    # truthiness, must gate the multi-season branch).
    output = _season_replacer("{season_number}", season=0, season_end=2).get_output()

    assert output == "00-S02"


def test_air_date_is_series_level_first_aired_distinct_from_episode_air_date() -> None:
    # {air_date} is series-level (parallels the movie {release_date} token) and
    # must differ from {episode_air_date}, which stays the selected episode's
    # own air date.
    output = _series_replacer("{air_date} {episode_air_date}").get_output()

    assert output == "2019-04-01 2024-02-03"


def test_series_nfo_tokens_render_selected_episode_context() -> None:
    file_path = Path("Show.S01E02.mkv")
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
        file_list_mediainfo={file_path: EXAMPLE_MEDIAINFO_OBJ},
        series_episode_map={
            file_path: {
                "season": 1,
                "episode": 2,
                "episode_name": "Selected Order Title",
                "episode_data": {
                    "seasonNumber": 1,
                    "number": 2,
                    "absoluteNumber": 22,
                    "name": "Selected Order Title",
                    "aired": "2024-02-03",
                },
            }
        },
    )

    output = TokenReplacer(
        media_input_obj=media_input,
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        token_string=(  # noqa: S106 - NFO template token string used as test fixture data, not a credential
            "{{ season_number }}|{{ episode_number }}|"
            "{{ episode_title_exact }}|{{ air_date }}|{{ episode_air_date }}"
        ),
        jinja_engine=Jinja2TemplateEngine(),
        season_number=1,
        episode_number=2,
    ).get_output()

    # EXAMPLE_SEARCH_PAYLOAD's tvdb_data now matches production's flat shape,
    # so {air_date} resolves to the series-level "firstAired" value;
    # {episode_air_date} still resolves from the selected episode.
    assert output == "1|2|Selected Order Title|2013-12-02|2024-02-03"


def test_series_pack_nfo_single_episode_tokens_stay_blank() -> None:
    file_one = Path("Show.S01E02.mkv")
    file_two = Path("Show.S01E03.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show.S01"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        file_list_mediainfo={
            file_one: EXAMPLE_MEDIAINFO_OBJ,
            file_two: EXAMPLE_MEDIAINFO_OBJ,
        },
        series_episode_map={
            file_one: {
                "season": 1,
                "episode": 2,
                "episode_name": "Episode Two",
                "episode_data": {
                    "seasonNumber": 1,
                    "number": 2,
                    "name": "Episode Two",
                    "aired": "2024-02-03",
                },
            },
            file_two: {
                "season": 1,
                "episode": 3,
                "episode_name": "Episode Three",
                "episode_data": {
                    "seasonNumber": 1,
                    "number": 3,
                    "name": "Episode Three",
                    "aired": "2024-02-10",
                },
            },
        },
    )

    output = TokenReplacer(
        media_input_obj=media_input,
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        token_string=(  # noqa: S106 - NFO template token string used as test fixture data, not a credential
            "{{ season_number }}|{{ episode_number }}|"
            "{{ episode_title_exact }}|{{ episode_metadata }}"
        ),
        jinja_engine=Jinja2TemplateEngine(),
        season_number=1,
        episode_number=None,
    ).get_output()

    assert output is not None
    first_line, metadata = output.split("|", 3)[0:3], output.split("|", 3)[3]
    assert first_line == ["1", "", ""]
    assert "Episode Two" in metadata
    assert "Episode Three" in metadata


def test_flat_token_with_episode_title_clean_only_does_not_return_none() -> None:
    # token string uses {episode_title_clean} but NOT {title_clean}; the
    # substring "title_clean" inside "episode_title_clean" previously caused
    # a KeyError on filled_tokens["title_clean"], swallowed into None output
    output = _series_replacer("{episode_title_clean}").get_output()

    assert output is not None
    assert output == "Selected Order Title"


def test_flat_original_title_clean_fallback_only_does_not_return_none() -> None:
    # token string uses {original_title_fallback_title_clean} alone; same substring
    # collision as above must not raise a KeyError and return None
    output = _series_replacer("{original_title_fallback_title_clean}").get_output()

    assert output is not None


def test_total_seasons_and_episodes_prefer_tmdb_counts() -> None:
    # TVDB's "seasons" list has one row per (season-type x season)
    # combination, so it's deliberately built "wrong" here (14 rows across
    # two season-types, including a season-0/specials row) to prove it's
    # ignored whenever TMDB's clean rollup counts are present.
    tvdb_seasons_rows = [
        {"number": season_num, "type": {"type": season_type}}
        for season_type in ("official", "dvd")
        for season_num in range(0, 7)  # season 0 (specials) + seasons 1-6
    ]
    assert len(tvdb_seasons_rows) == 14

    replacer = _series_search_replacer(
        tmdb_data={"number_of_seasons": 5, "number_of_episodes": 62},
        tvdb_data={"seasons": tvdb_seasons_rows},
    )

    assert replacer._total_seasons(_td()) == "5"
    assert replacer._total_episodes(_td()) == "62"


def test_total_seasons_falls_back_to_tvdb_filtered_count_excluding_special() -> None:
    # no TMDB counts available; TVDB's raw "seasons" rows span two
    # season-types (14 rows total) but only 6 real seasons (season 0 is
    # specials and must be excluded).
    tvdb_seasons_rows = [
        {"number": season_num, "type": {"type": season_type}}
        for season_type in ("official", "dvd")
        for season_num in range(0, 7)
    ]

    replacer = _series_search_replacer(
        tmdb_data=None,
        tvdb_data={"seasons": tvdb_seasons_rows},
    )

    assert replacer._total_seasons(_td()) == "6"


def test_total_seasons_fallback_prefers_official_season_type_when_listed_after_others() -> (
    None
):
    # TVDB's "seasons" list has no ordering guarantee; a payload can list
    # "dvd" (or other non-official) rows before "official" rows for the same
    # series. The fallback must still count the "official" order (the
    # codebase's canonical/aired order -- see TVDBSeasonType.AIRED_ORDER and
    # media_search.py's `season_type.api_param == "official"` checks), not
    # whichever type happens to appear first in the list.
    tvdb_seasons_rows = [
        # dvd rows come first and, if wrongly preferred, would report 7
        # seasons instead of the correct official count of 5.
        {"number": season_num, "type": {"type": "dvd"}}
        for season_num in range(0, 8)  # season 0 (specials) + 7 dvd seasons
    ] + [
        {"number": season_num, "type": {"type": "official"}}
        for season_num in range(0, 6)  # season 0 (specials) + 5 official seasons
    ]

    replacer = _series_search_replacer(
        tmdb_data=None,
        tvdb_data={"seasons": tvdb_seasons_rows},
    )

    assert replacer._total_seasons(_td()) == "5"


def test_total_episodes_falls_back_to_tvdb_excluding_special_episodes() -> None:
    # no TMDB counts available; TVDB's "episodes" rows include a season-0
    # (specials) episode that must be excluded from the total.
    tvdb_episodes_rows = [
        {"seasonNumber": 0, "number": 1},
        {"seasonNumber": 1, "number": 1},
        {"seasonNumber": 1, "number": 2},
        {"seasonNumber": 2, "number": 1},
    ]

    replacer = _series_search_replacer(
        tmdb_data=None,
        tvdb_data={"episodes": tvdb_episodes_rows},
    )

    assert replacer._total_episodes(_td()) == "3"


def test_jinja_nfo_rendering_only_evaluates_referenced_tokens() -> None:
    file_path = Path("Missing.MediaInfo.File.S01E02.mkv")
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
    )

    output = TokenReplacer(
        media_input_obj=media_input,
        media_search_obj=MediaSearchPayload(media_type=MediaType.SERIES),
        token_string="{{ title }}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        jinja_engine=Jinja2TemplateEngine(),
    ).get_output()

    assert output == "Missing MediaInfo File"


def test_get_mi_synopsis_handles_no_video_track() -> None:
    # A file with no video track (e.g. an audio-only or corrupt rip) must not
    # crash the whole render; get_mi_synopsis should degrade gracefully like
    # the already-guarded audio loop below it.
    fake_mi_no_video = Mock(spec=MediaInfo)
    fake_mi_no_video.video_tracks = []
    fake_mi_no_video.audio_tracks = []

    replacer = _series_replacer("")
    out = replacer.get_mi_synopsis(fake_mi_no_video)

    assert isinstance(out, str)


def test_media_type_token_renders_series() -> None:
    output = TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string="{{ media_type }}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        jinja_engine=Jinja2TemplateEngine(),
    ).get_output()

    assert output == "Series"


def test_media_type_token_drives_the_series_branch_of_a_conditional() -> None:
    output = TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string='{% if media_type == "Series" %}series{% else %}movie{% endif %}',  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        jinja_engine=Jinja2TemplateEngine(),
    ).get_output()

    assert output == "series"


@pytest.mark.parametrize(
    ("anilist_id", "anilist_data", "episode_format", "expected"),
    [
        ("123", None, EpisodeFormat.STANDARD, "Anime"),
        (None, {"id": 123}, EpisodeFormat.STANDARD, "Anime"),
        (None, None, EpisodeFormat.ANIME_ABSOLUTE, "Anime"),
        (None, None, EpisodeFormat.STANDARD, ""),
    ],
)
def test_is_anime_token_covers_each_signal(
    anilist_id: str | None,
    anilist_data: dict[str, int] | None,
    episode_format: EpisodeFormat,
    expected: str,
) -> None:
    # Each of the three positive signals gets its own case: a change that drops
    # one of them from the shared helper would otherwise still pass.
    media_file = Path("Show.S01E01.mkv")
    media_input = MediaInputPayload(
        input_path=media_file,
        media_type=MediaType.SERIES,
        file_list=[media_file],
        file_list_mediainfo={media_file: EXAMPLE_MEDIAINFO_OBJ},
        series_episode_format=episode_format,
    )

    output = TokenReplacer(
        media_input_obj=media_input,
        token_string="{{ is_anime }}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        media_search_obj=MediaSearchPayload(
            media_type=MediaType.SERIES,
            anilist_id=anilist_id,
            anilist_data=anilist_data,
        ),
        jinja_engine=Jinja2TemplateEngine(),
    ).get_output()

    assert output == expected


def test_is_anime_token_is_falsy_in_a_conditional_when_not_anime() -> None:
    # Guards the reason the token renders "Anime"/"" instead of "True"/"False":
    # a non-empty string is truthy in Jinja, so "False" would break every
    # {% if is_anime %} block.
    output = TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string="{% if is_anime %}anime{% else %}not anime{% endif %}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        jinja_engine=Jinja2TemplateEngine(),
    ).get_output()

    assert output == "not anime"


def _series_audio_replacer() -> TokenReplacer:
    # `_series_replacer` builds a payload with no MediaInfo, so audio tokens
    # would fall through to guessit. The example payload carries a real
    # MediaInfo object whose first audio track is MLP FBA without the 16-ch
    # variant, which is the non-Atmos case.
    return TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string="{audio_codec}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        flatten=True,
        file_name_mode=True,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
    )


def test_audio_codec_tokens_when_there_is_no_atmos() -> None:
    replacer = _series_audio_replacer()

    assert replacer._audio_codec(_td()) == "TrueHD"
    assert replacer._audio_codec_no_atmos(_td()) == "TrueHD"
    assert replacer._atmos(_td()) == ""


_TWO_PART_START = {
    "seasonNumber": 1,
    "number": 1,
    "absoluteNumber": 1,
    "name": "Lost & Found (1)",
    "aired": "2021-10-28",
}
_TWO_PART_END = {
    "seasonNumber": 1,
    "number": 2,
    "absoluteNumber": 2,
    "name": "Lost & Found (2)",
    "aired": "2021-10-28",
}


def _two_part_replacer(
    token: str,
    *,
    file_name_mode: bool = True,
    end_payload: dict[str, object] | None = None,
    override: str | None = None,
    override_tokens: dict[str, str] | None = None,
) -> TokenReplacer:
    """A file covering S01E01-E02, the two halves of one story.

    The real shape from ``issues.md``: TVDB lists the premiere as two
    episodes, the release ships it as one file.
    """
    mapping: dict[str, object] = {
        "season": 1,
        "episode": 1,
        "episode_end": 2,
        "episode_list": [1, 2],
        "episode_name": "Lost & Found (1)",
        "episode_data": dict(_TWO_PART_START),
    }
    if override is not None:
        mapping["episode_title_override"] = override

    return _span_replacer(
        token,
        file_name_mode=file_name_mode,
        episodes=[dict(_TWO_PART_START), dict(end_payload or _TWO_PART_END)],
        start_payload=dict(_TWO_PART_START),
        episode_end=2,
        mapping=mapping,
        override_tokens=override_tokens,
    )


#: A whole template rather than a bare token: in file_name_mode a name that
#: resolves to nothing is rejected and get_output() returns None, so a bare
#: assertion would pass without proving the rest of the name survived.
_TWO_PART_TEMPLATE = "Show S{season_number|zfill(2)}E{episode_number|zfill(2)} {episode_title_exact} 1080p"


def test_a_two_part_episode_is_named_by_the_title_its_parts_share() -> None:
    """The file holds one story, and that story has a name.

    Blanking the title left the premiere renaming to a bare
    "Show.S01E01-02.1080p", throwing away the only name the file had --
    while every other file in the pack kept theirs.
    """
    output = _two_part_replacer(_TWO_PART_TEMPLATE).get_output()

    assert output == "Show.S01E01-02.Lost.&.Found.1080p.mkv"


def test_a_span_of_unrelated_episodes_is_still_left_unnamed() -> None:
    """Naming it after the first would describe only part of the file."""
    unrelated = {"seasonNumber": 1, "number": 2, "name": "Starstruck"}

    output = _two_part_replacer(_TWO_PART_TEMPLATE, end_payload=unrelated).get_output()

    assert output == "Show.S01E01-02.1080p.mkv"


def test_a_span_with_an_unresolvable_episode_is_left_unnamed() -> None:
    """A title covering only half the file is worse than no title."""
    unknown = {"seasonNumber": 1, "number": 99, "name": "Elsewhere"}

    output = _two_part_replacer(_TWO_PART_TEMPLATE, end_payload=unknown).get_output()

    assert output == "Show.S01E01-02.1080p.mkv"


def test_a_span_carries_no_title_into_a_tracker_release_name() -> None:
    """Tracker rules name the episode only where there is one to name.

    The filename convention is the opposite, so the two modes differ.
    """
    output = _two_part_replacer(_TWO_PART_TEMPLATE, file_name_mode=False).get_output()

    assert output == "Show S01E01-02 1080p"


def test_a_row_title_override_names_a_span_however_the_user_wants() -> None:
    output = _two_part_replacer(
        _TWO_PART_TEMPLATE, override="Lost and Found"
    ).get_output()

    assert output == "Show.S01E01-02.Lost.and.Found.1080p.mkv"


def test_a_row_title_override_beats_a_pack_wide_override() -> None:
    """Both are the user's, but one names this file and the other names all.

    A pack-wide value is applied before the token is ever resolved, so
    without this the per-row column could never take effect.
    """
    output = _two_part_replacer(
        _TWO_PART_TEMPLATE,
        override="Lost and Found",
        override_tokens={"episode_title_exact": "Pack Wide"},
    ).get_output()

    assert output == "Show.S01E01-02.Lost.and.Found.1080p.mkv"


def test_a_pack_wide_override_still_applies_where_no_row_overrides_it() -> None:
    output = _two_part_replacer(
        _TWO_PART_TEMPLATE,
        override_tokens={"episode_title_exact": "Pack Wide"},
    ).get_output()

    assert output == "Show.S01E01-02.Pack.Wide.1080p.mkv"
