from collections.abc import Callable
from pathlib import Path

from pymediainfo import MediaInfo
import pytest

from nfotokens import Credits, MediaSearch, NfoTokensError, Overrides, open_release
from nfotokens.enums import MediaType
from nfotokens.release import EPISODE_NAME, MOVIE_NAME, SEASON_NAME, line_tokens

Make = Callable[..., Path]
MOVIE = "The.Movie.2024.REPACK.Directors.Cut.1080p.BluRay.DD5.1.x264-SRC.mkv"
PACK = "Some.Show.S01.1080p.AMZN.WEB-DL-SRC"


def _pack(make: Make) -> Path:
    for name in (
        "Some.Show.S01E01.First.One.1080p.AMZN.WEB-DL.DDP5.1.H.264-SRC",
        "Some.Show.S01E02E03.Two.More.1080p.AMZN.WEB-DL.DDP5.1.H.264-SRC",
    ):
        path = make(f"{PACK}/{name}.mkv")
        make(f"{PACK}/{name}.en.srt")
    return path.parent


def test_a_movie_is_named_from_its_file(make: Make) -> None:
    release = open_release(make(MOVIE))
    assert release.file_name(MOVIE_NAME) == (
        "The.Movie.2024.Directors.Cut.REPACK.1080p.BluRay.DD.5.1.x264-SRC.mkv"
    )
    assert release.title("{title} {release_year_parentheses} {resolution}") == (
        "The Movie (2024) 1080p"
    )


def test_a_group_given_is_the_one_named(make: Make) -> None:
    release = open_release(make(MOVIE))
    release.credits = Credits(group="MINE")
    assert (release.file_name(MOVIE_NAME) or "").endswith("x264-MINE.mkv")


def test_what_is_known_wins_over_the_name(make: Make) -> None:
    release = open_release(
        make(MOVIE), search=MediaSearch(title="Another Title", year=1999)
    )
    release.overrides = Overrides(tokens={"edition": "Final Cut"})
    assert release.title("{title} {release_year} {edition}") == (
        "Another Title 1999 Final Cut"
    )


def test_a_pack(make: Make) -> None:
    release = open_release(_pack(make))
    assert release.is_series
    assert [release.file_name(EPISODE_NAME, f) for f in release.media.file_list] == [
        "Some.Show.S01E01.First.One.1080p.AMZN.WEB-DL.DD.5.1.H.264-SRC.mkv",
        # a title is one episode's, so a file of two has none
        "Some.Show.S01E02-03.1080p.AMZN.WEB-DL.DD.5.1.H.264-SRC.mkv",
    ]
    assert release.folder_name(SEASON_NAME) == (
        "Some.Show.S01.1080p.AMZN.WEB-DL.DD.5.1.H.264-SRC"
    )


def test_a_plan_takes_the_folder_and_the_subtitles_along(make: Make) -> None:
    pack = _pack(make)
    plan = open_release(pack).rename_plan("{title} {episode_number}", folder="{title}")
    assert plan.directory_targets == {pack: pack.parent / "Some.Show"}
    assert {target.name for target in plan.file_targets.values()} == {
        "Some.Show.1.mkv",
        "Some.Show.1.en.srt",
        "Some.Show.02-03.mkv",
        "Some.Show.02-03.en.srt",
    }


def test_a_file_with_no_episode_is_not_given_a_name(make: Make) -> None:
    make("Show/Show.S01E01.1080p.mkv")
    path = make("Show/Show.Something.1080p.mkv")
    release = open_release(path.parent, media_type=MediaType.SERIES)
    with pytest.raises(NfoTokensError, match=r"Show\.Something"):
        release.rename_plan()


def test_an_nfo(make: Make) -> None:
    release = open_release(make(MOVIE))
    release.overrides = Overrides(user_tokens={"usr_note": "hi"})
    nfo = release.render(
        "{{ title }}\n{% if edition %}\n{{ edition }}\n{% endif %}\n"
        "{{ audio_format_info }} {{ usr_note }}{{ nothing }}"
    )
    assert nfo == "The Movie\nDirectors Cut\nAudio Coding 3 hi"


def test_every_token_has_a_value_in_one_go(make: Make) -> None:
    values = open_release(make(MOVIE)).tokens()
    assert values["title"] == "The Movie"
    assert values["video_width"] == "1920"
    assert values["re_release"] == "REPACK"
    assert values["release_notes"] == ""
    assert values["shared_with_html"].endswith("</a>")


def test_samples_and_other_files_are_left_out(make: Make) -> None:
    video = make(f"Movie/{MOVIE}")
    make("Movie/Sample/movie-sample.mkv")
    make("Movie/info.nfo")
    assert open_release(video.parent).media.file_list == [video]


@pytest.mark.parametrize("name", ["Empty/readme.txt", "Disc/BDMV/STREAM/00001.mkv"])
def test_a_folder_it_cannot_name_is_refused(make: Make, name: str) -> None:
    make(name)
    folder = Path(name).parts[0]
    root = make(f"{folder}/x.txt").parent
    with pytest.raises(NfoTokensError):
        open_release(root)


def test_something_that_is_no_video_is_refused(make: Make) -> None:
    with pytest.raises(NfoTokensError):
        open_release(make("nothing.txt").with_name("gone.mkv"))
    fake = make("fake.txt").rename(make("fake.txt").with_name("fake.mkv"))
    with pytest.raises(NfoTokensError, match="finds no video"):
        open_release(fake)


def test_without_mediainfo(make: Make) -> None:
    release = open_release(make(MOVIE), media_info=False)
    assert release.title("{title} {release_year}") == "The Movie 2024"


def test_line_tokens() -> None:
    assert line_tokens("{a}.S{b|zfill(2)}{:opt=-:c}") == ["a", "b", "c"]


def test_languages_are_in_the_order_of_the_tracks(make: Make) -> None:
    release = open_release(make(MOVIE))
    tracks = "".join(
        f'<track type="Audio"><Language>{code}</Language></track>'
        for code in ("ja", "en", "ja", "fr", "de")
    )
    report = MediaInfo(f"<Mediainfo><File>{tracks}</File></Mediainfo>")
    media = release.media
    media.file_list_mediainfo = dict.fromkeys(media.file_list_mediainfo, report)
    assert release.title(
        "{audio_language_2_iso_639_1} {audio_language_all_iso_639_2} {audio_language_all_full}"
    ) == ("JA+EN JPN+ENG+FRE+GER Japanese English French German")
