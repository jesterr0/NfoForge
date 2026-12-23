from datetime import date, datetime
from pathlib import Path

import pytest

from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.core.series.match import match_by_absolute, match_by_air_date
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.multi_episode_style import MultiEpisodeStyle
from nfoforge.enums.series import EpisodeFormat
from nfoforge.enums.token_replacer import ColonReplace, UnfilledTokenRemoval
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.payloads.series import (
    SeriesReleaseInfo,
    build_series_release_info,
    describe_missing_upload_fields,
    describe_multi_season_pack,
)
from nfotokens.tokens import FileToken


def test_build_series_release_info_uses_episode_mapping_for_pack() -> None:
    file_one = Path("Show.S02E03.mkv")
    file_two = Path("Show.S02E04.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Season 2"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 2, "episode": 3},
            file_two: {"season": 2, "episode": 4},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.is_series is True
    assert release_info.is_pack is True
    assert release_info.season == 2
    assert release_info.episode_start == 3
    assert release_info.episode_end == 4
    assert release_info.display_tag == "S02"


def test_build_series_release_info_detects_special() -> None:
    file_path = Path("Show.S00E01.Special.mkv")
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
    )

    release_info = build_series_release_info(media_input)

    assert release_info.is_special is True
    assert release_info.display_tag == "S00E01"


def test_season_tag_with_season_end_none_direct_construction() -> None:
    # build_series_release_info always sets season_end (via max()), so this
    # exercises SeriesReleaseInfo's own season_tag/is_special defaults when
    # constructed directly with season_end left at None -- a specials
    # season (0) must still render "S00" and be flagged special, and a
    # normal season must still render its own tag, not blow up on the
    # missing season_end.
    specials = SeriesReleaseInfo(
        media_type=MediaType.SERIES,
        input_path=None,
        primary_file=None,
        title_path=None,
        season=0,
        season_end=None,
    )
    assert specials.season_tag == "S00"
    assert specials.is_special is True

    season_two = SeriesReleaseInfo(
        media_type=MediaType.SERIES,
        input_path=None,
        primary_file=None,
        title_path=None,
        season=2,
        season_end=None,
    )
    assert season_two.season_tag == "S02"
    assert season_two.is_special is False


def test_build_series_release_info_multi_season_pack_renders_season_range() -> None:
    # a pack spanning multiple seasons (e.g. S01-S05) must keep the season
    # span instead of collapsing to the lowest season via min()
    file_one = Path("Show.S01E01.mkv")
    file_two = Path("Show.S05E10.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Seasons 1-5"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 1, "episode": 1},
            file_two: {"season": 5, "episode": 10},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 1
    assert release_info.season_end == 5
    assert release_info.display_tag == "S01-S05"


def test_build_series_release_info_single_season_pack_tag_unchanged() -> None:
    # a pack confined to a single season must still render "S02", not a
    # degenerate "S02-S02" range
    file_one = Path("Show.S02E01.mkv")
    file_two = Path("Show.S02E02.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Season 2"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 2, "episode": 1},
            file_two: {"season": 2, "episode": 2},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 2
    assert release_info.season_end in (2, None)
    assert release_info.display_tag == "S02"


def test_build_series_release_info_single_episode_season_end_unchanged() -> None:
    # a single episode (not a pack) must render exactly as before
    file_path = Path("Show.S01E01.mkv")
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
        series_episode_map={file_path: {"season": 1, "episode": 1}},
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 1
    assert release_info.season_end in (1, None)
    assert release_info.display_tag == "S01E01"


def test_build_series_release_info_pure_specials_pack_is_special() -> None:
    # a pack where every season is 0 is a genuine specials pack
    file_one = Path("Show.S00E01.mkv")
    file_two = Path("Show.S00E02.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Specials"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 0, "episode": 1},
            file_two: {"season": 0, "episode": 2},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 0
    assert release_info.season_end == 0
    assert release_info.is_special is True


def test_build_series_release_info_mixed_specials_and_season_pack_not_special() -> None:
    # a pack containing season 0 alongside a real season must NOT be flagged
    # special -- season == 0 only because min() picks the specials season
    file_one = Path("Show.S00E01.mkv")
    file_two = Path("Show.S01E01.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Season 1 Plus Specials"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 0, "episode": 1},
            file_two: {"season": 1, "episode": 1},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 0
    assert release_info.season_end == 1
    assert release_info.is_special is False


def test_release_info_token_kwargs_omit_episode_for_pack() -> None:
    file_one = Path("Show.S02E03.mkv")
    file_two = Path("Show.S02E04.mkv")
    release_info = build_series_release_info(
        MediaInputPayload(
            input_path=Path("Show Season 2"),
            media_type=MediaType.SERIES,
            file_list=[file_one, file_two],
            series_episode_map={
                file_one: {"season": 2, "episode": 3},
                file_two: {"season": 2, "episode": 4},
            },
            series_episode_format=EpisodeFormat.STANDARD,
        )
    )

    assert ProcessBackEnd._release_info_token_kwargs(
        release_info, MultiEpisodeStyle.RANGE
    ) == {
        "season_number": 2,
        "season_end": 2,
        "episode_number": None,
        "episode_format": EpisodeFormat.STANDARD,
        "multi_episode_style": MultiEpisodeStyle.RANGE,
    }


def test_release_info_token_kwargs_multi_season_pack_feeds_range_into_token_replacer() -> (
    None
):
    # end-to-end proof of the bug this task fixes: a complete-series pack
    # spanning seasons 1-5 must title/NFO as "S01-S05", not collapse to just
    # the lowest season ("S01"). release_info -> _release_info_token_kwargs
    # -> TokenReplacer -> the default series token shape
    # ("S{season_number|zfill(2)}").
    file_one = Path("Show.S01E01.mkv")
    file_two = Path("Show.S05E10.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Seasons 1-5"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 1, "episode": 1},
            file_two: {"season": 5, "episode": 10},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )
    release_info = build_series_release_info(media_input)

    kwargs = ProcessBackEnd._release_info_token_kwargs(
        release_info, MultiEpisodeStyle.RANGE
    )
    assert kwargs["season_number"] == 1
    assert kwargs["season_end"] == 5

    output = TokenReplacer(
        media_input_obj=media_input,
        media_search_obj=MediaSearchPayload(media_type=MediaType.SERIES),
        token_string="S{season_number|zfill(2)}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
        colon_replace=ColonReplace.REPLACE_WITH_DASH,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        **kwargs,
    ).get_output()

    assert output == "S01-S05"


def test_build_series_release_info_reads_episode_end_from_single_file_mapping() -> None:
    # a single file's multi-episode range (not a multi-file pack) should
    # still surface via SeriesReleaseInfo.episode_end
    file_path = Path("Show.S01E01E02.mkv")
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
        series_episode_map={
            file_path: {"season": 1, "episode": 1, "episode_end": 2},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 1
    assert release_info.episode_start == 1
    assert release_info.episode_end == 2
    assert release_info.is_pack is False
    assert release_info.display_tag == "S01E01-E02"


def test_build_series_release_info_single_episode_mapping_unchanged() -> None:
    # mappings without an "episode_end" key still behave as a normal
    # single episode
    file_path = Path("Show.S01E01.mkv")
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
        series_episode_map={file_path: {"season": 1, "episode": 1}},
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.episode_start == 1
    assert release_info.episode_end == 1
    assert release_info.display_tag == "S01E01"


def test_match_by_absolute_maps_files_to_absolute_numbered_episodes() -> None:
    files_parsed = {"ep25.mkv": 25, "ep26.mkv": 26}
    absolute_episodes = [
        {"seasonNumber": 2, "number": 3, "absoluteNumber": 25, "name": "Ep 25"},
        {"seasonNumber": 2, "number": 4, "absoluteNumber": 26, "name": "Ep 26"},
    ]

    matches = match_by_absolute(files_parsed, absolute_episodes)

    assert matches["ep25.mkv"]["seasonNumber"] == 2
    assert matches["ep25.mkv"]["number"] == 3
    assert matches["ep26.mkv"]["seasonNumber"] == 2
    assert matches["ep26.mkv"]["number"] == 4


def test_match_by_absolute_skips_unmatched_absolute_numbers() -> None:
    files_parsed = {"ep99.mkv": 99}
    absolute_episodes = [{"seasonNumber": 2, "number": 3, "absoluteNumber": 25}]

    assert match_by_absolute(files_parsed, absolute_episodes) == {}


def test_match_by_absolute_skips_files_with_no_parsed_number() -> None:
    files_parsed = {"no_number.mkv": None}
    absolute_episodes = [{"seasonNumber": 1, "number": 1, "absoluteNumber": 1}]

    assert match_by_absolute(files_parsed, absolute_episodes) == {}


def test_match_by_absolute_handles_empty_inputs() -> None:
    assert match_by_absolute({}, []) == {}
    assert match_by_absolute({"ep1.mkv": 1}, []) == {}
    assert match_by_absolute({}, [{"absoluteNumber": 1}]) == {}


def test_match_by_absolute_duplicate_absolute_numbers_first_wins() -> None:
    # if TVDB data ever contains two entries sharing the same absoluteNumber
    # (e.g. a data glitch or overlapping season types), the first one seen
    # must win rather than being silently overwritten by a later duplicate.
    files_parsed = {"ep25.mkv": 25}
    absolute_episodes = [
        {"seasonNumber": 2, "number": 3, "absoluteNumber": 25, "name": "First"},
        {"seasonNumber": 9, "number": 9, "absoluteNumber": 25, "name": "Second"},
    ]

    matches = match_by_absolute(files_parsed, absolute_episodes)

    assert matches["ep25.mkv"]["name"] == "First"
    assert matches["ep25.mkv"]["seasonNumber"] == 2
    assert matches["ep25.mkv"]["number"] == 3


def test_match_by_air_date_matches_file_parsed_date_to_episode_aired_date() -> None:
    files_parsed = {"Show.2024.05.01.mkv": date(2024, 5, 1)}
    episodes = [
        {"seasonNumber": 1, "number": 1, "aired": "2024-05-01", "name": "Day One"},
        {"seasonNumber": 1, "number": 2, "aired": "2024-05-02", "name": "Day Two"},
    ]

    matches = match_by_air_date(files_parsed, episodes)

    assert matches["Show.2024.05.01.mkv"]["seasonNumber"] == 1
    assert matches["Show.2024.05.01.mkv"]["number"] == 1
    assert matches["Show.2024.05.01.mkv"]["name"] == "Day One"


def test_match_by_air_date_normalizes_datetime_against_iso_string() -> None:
    # guessit can return either a `datetime.date` or `datetime.datetime` for
    # a parsed date; the episode's "aired" field is always an ISO
    # "YYYY-MM-DD" string. Both must normalize to the same comparison key.
    files_parsed = {"a.mkv": datetime(2024, 5, 1, 0, 0, 0), "b.mkv": date(2024, 5, 1)}
    episodes = [{"seasonNumber": 1, "number": 1, "aired": "2024-05-01"}]

    matches = match_by_air_date(files_parsed, episodes)

    assert matches["a.mkv"]["number"] == 1
    assert matches["b.mkv"]["number"] == 1


def test_match_by_air_date_skips_unmatched_dates() -> None:
    files_parsed = {"Show.2024.12.25.mkv": date(2024, 12, 25)}
    episodes = [{"seasonNumber": 1, "number": 1, "aired": "2024-05-01"}]

    assert match_by_air_date(files_parsed, episodes) == {}


def test_match_by_air_date_skips_files_with_no_parsed_date() -> None:
    files_parsed = {"no_date.mkv": None}
    episodes = [{"seasonNumber": 1, "number": 1, "aired": "2024-05-01"}]

    assert match_by_air_date(files_parsed, episodes) == {}


def test_match_by_air_date_handles_empty_inputs() -> None:
    assert match_by_air_date({}, []) == {}
    assert match_by_air_date({"a.mkv": date(2024, 5, 1)}, []) == {}
    assert match_by_air_date({}, [{"aired": "2024-05-01"}]) == {}


@pytest.mark.parametrize(
    ("file_name", "expected_season", "expected_episode"),
    [
        # guessit reads the leading "0" of the absolute number "087" as a
        # season; UNIT3D renders season 0 as "Special {episode}", so trusting
        # it would upload absolute-numbered anime mis-categorized as a special
        # rather than failing loudly. Season must come back unresolved instead.
        ("Anime.Title.-.087.1080p.BluRay.x264-GROUP.mkv", None, 87),
        # bracketed absolute forms give guessit no season at all
        ("[Group] Anime Title - 087 [1080p][HEVC].mkv", None, 87),
        ("[Group] Anime Title - 12 (1080p) [ABCD1234].mkv", None, 12),
        # the conventional form survives the fallback intact
        ("Anime.Title.S02E11.1080p.BluRay.x264-GROUP.mkv", 2, 11),
        # ...and so does a genuine specials release, whose filename actually
        # names the specials season
        ("Show.Name.S00E03.1080p.WEB-DL.x264-GROUP.mkv", 0, 3),
        # a date-based episode yields neither
        ("The.Daily.Show.2024.01.15.1080p.WEB.h264-GROUP.mkv", None, None),
    ],
)
def test_build_series_release_info_fallback_season_episode(
    file_name: str, expected_season: int | None, expected_episode: int | None
) -> None:
    file_path = Path(file_name)
    media_input = MediaInputPayload(
        input_path=file_path,
        media_type=MediaType.SERIES,
        file_list=[file_path],
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == expected_season
    assert release_info.episode_start == expected_episode


def test_build_series_release_info_fallback_only_fills_missing_dimension() -> None:
    # the mapping supplies seasons but no episode numbers. The filename-parsing
    # fallback must backfill episodes only -- appending its own seasons on top
    # of the mapped ones would widen season_end to a value the user never
    # chose (here S03 from file_two's name, over the mapped S01).
    file_one = Path("Show.S03E01.mkv")
    file_two = Path("Show.S03E02.mkv")
    media_input = MediaInputPayload(
        input_path=Path("Show Season 1"),
        media_type=MediaType.SERIES,
        file_list=[file_one, file_two],
        series_episode_map={
            file_one: {"season": 1, "episode": None},
            file_two: {"season": 1, "episode": None},
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )

    release_info = build_series_release_info(media_input)

    assert release_info.season == 1
    assert release_info.season_end == 1
    assert release_info.episode_start == 1
    assert release_info.episode_end == 2


def test_missing_upload_fields_pack_needs_only_a_season() -> None:
    # UNIT3D expresses a pack as episode 0, so a pack with no resolvable
    # episode number is complete as long as it has a season.
    file_one = Path("Show.S02E03.mkv")
    file_two = Path("Show.S02E04.mkv")
    release_info = build_series_release_info(
        MediaInputPayload(
            input_path=Path("Show Season 2"),
            media_type=MediaType.SERIES,
            file_list=[file_one, file_two],
            series_episode_map={
                file_one: {"season": 2, "episode": 3},
                file_two: {"season": 2, "episode": 4},
            },
            series_episode_format=EpisodeFormat.STANDARD,
        )
    )

    assert release_info.is_pack is True
    assert release_info.missing_upload_fields() == ()
    assert describe_missing_upload_fields(release_info) is None


def test_missing_upload_fields_single_episode_needs_both() -> None:
    file_path = Path("Show.S01E01.mkv")
    complete = build_series_release_info(
        MediaInputPayload(
            input_path=file_path,
            media_type=MediaType.SERIES,
            file_list=[file_path],
            series_episode_map={file_path: {"season": 1, "episode": 1}},
            series_episode_format=EpisodeFormat.STANDARD,
        )
    )
    assert complete.missing_upload_fields() == ()

    # a date-based episode the fallback can't read, mapped by neither season
    # nor episode -- the exact shape that reached UNIT3D with the fields
    # silently dropped from the payload.
    unresolved_path = Path("The.Daily.Show.2024.01.15.1080p.WEB.h264-GROUP.mkv")
    unresolved = build_series_release_info(
        MediaInputPayload(
            input_path=unresolved_path,
            media_type=MediaType.SERIES,
            file_list=[unresolved_path],
            series_episode_map={unresolved_path: {"season": None, "episode": None}},
            series_episode_format=EpisodeFormat.STANDARD,
        )
    )
    assert unresolved.missing_upload_fields() == ("season", "episode")
    message = describe_missing_upload_fields(unresolved)
    assert message is not None
    assert "season number and episode number" in message


def test_missing_upload_fields_ignores_movies() -> None:
    movie_path = Path("Example.Movie.2024.1080p.WEB-DL.H.264.mkv")
    release_info = build_series_release_info(
        MediaInputPayload(
            input_path=movie_path,
            media_type=MediaType.MOVIE,
            file_list=[movie_path],
        )
    )

    assert release_info.missing_upload_fields() == ()
    assert describe_missing_upload_fields(release_info) is None


def _release(seasons: dict[Path, int]) -> SeriesReleaseInfo:
    media_input = MediaInputPayload(
        input_path=Path("Show Pack"),
        media_type=MediaType.SERIES,
        file_list=list(seasons),
        series_episode_map={
            path: {"season": season, "episode": index}
            for index, (path, season) in enumerate(seasons.items(), start=1)
        },
        series_episode_format=EpisodeFormat.STANDARD,
    )
    return build_series_release_info(media_input)


def test_describe_multi_season_pack_names_both_bounds() -> None:
    message = describe_multi_season_pack(
        _release({Path("Show.S01E01.mkv"): 1, Path("Show.S05E10.mkv"): 5})
    )

    assert message is not None
    assert "seasons 1 to 5" in message
    # the season it will actually be filed under has to be stated outright
    assert "file it under season 1" in message


def test_describe_multi_season_pack_silent_for_single_season() -> None:
    assert (
        describe_multi_season_pack(
            _release({Path("Show.S01E01.mkv"): 1, Path("Show.S01E02.mkv"): 1})
        )
        is None
    )


def test_describe_multi_season_pack_silent_for_single_episode() -> None:
    assert describe_multi_season_pack(_release({Path("Show.S01E01.mkv"): 1})) is None


def test_describe_multi_season_pack_silent_for_movies() -> None:
    media_input = MediaInputPayload(
        input_path=Path("Movie.2024.mkv"),
        media_type=MediaType.MOVIE,
        file_list=[Path("Movie.2024.mkv")],
    )
    assert describe_multi_season_pack(build_series_release_info(media_input)) is None
