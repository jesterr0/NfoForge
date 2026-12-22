from collections.abc import Callable
import json
from pathlib import Path

import pytest

from nfotokens import MediaSearch, cli
from nfotokens.enums import MediaType
from nfotokens.tmdb import TmdbError, parse_reference

Make = Callable[..., Path]
Output = pytest.CaptureFixture[str]
MOVIE = "The.Movie.2024.1080p.BluRay.DD5.1.x264-SRC"
NEW = "The.Movie.2024.1080p.BluRay.DD.5.1.x264-SRC"


def test_rename_only_shows_until_told_to(make: Make, capsys: Output) -> None:
    file = make(f"{MOVIE}.mkv")
    assert cli.main(["rename", str(file)]) == 0
    out = capsys.readouterr().out
    assert f"-> {NEW}.mkv" in out
    assert "Nothing was renamed" in out
    assert file.exists()


def test_rename_and_undo(make: Make, capsys: Output) -> None:
    file, subtitle = make(f"M/{MOVIE}.mkv"), make(f"M/{MOVIE}.en.srt")
    arguments = ["rename", str(file.parent), "--folder", "{title}", "--apply"]
    assert cli.main(arguments) == 0
    folder = file.parent.with_name("The.Movie")
    assert {p.name for p in folder.iterdir()} == {f"{NEW}.mkv", f"{NEW}.en.srt"}

    assert cli.main(["undo"]) == 0
    assert file.exists()
    assert subtitle.exists()
    assert not folder.exists()
    assert cli.main(["undo"]) == 1
    assert "no rename to put back" in capsys.readouterr().err


def test_a_name_that_is_taken_changes_nothing(make: Make, capsys: Output) -> None:
    file, taken = make(f"{MOVIE}.mkv"), make("Taken.mkv")
    arguments = ["rename", str(file), "-t", "Taken"]
    for more in ([], ["--apply"]):
        assert cli.main([*arguments, *more]) == 1
        assert "Taken.mkv" in capsys.readouterr().err
    assert file.exists()
    assert taken.exists()


def test_a_token_nobody_has_is_refused(make: Make, capsys: Output) -> None:
    file = str(make(f"{MOVIE}.mkv"))
    assert cli.main(["rename", file, "-t", "{titel}"]) == 1
    assert "did you mean {title}?" in capsys.readouterr().err
    assert cli.main(["tokens", file, "--set", "edtion=x"]) == 1
    assert "did you mean edition?" in capsys.readouterr().err


def test_tokens(make: Make, capsys: Output) -> None:
    file = str(make(f"{MOVIE}.mkv"))
    assert cli.main(["tokens", file, "--json", "--set", "edition=Uncut"]) == 0
    values = json.loads(capsys.readouterr().out)
    assert values["resolution"] == "1080p"
    assert values["edition"] == "Uncut"
    assert "release_notes" not in values
    assert cli.main(["tokens"]) == 0
    assert "release_notes" in capsys.readouterr().out


def test_render(make: Make, tmp_path: Path, capsys: Output) -> None:
    file = make(f"{MOVIE}.mkv")
    template, notes = tmp_path / "t.j2", tmp_path / "notes.txt"
    template.write_text("{{ title }} {{ usr_a }} {{ nope }}", encoding="utf-8")
    notes.write_text("né", encoding="utf-8")
    out = tmp_path / "out.nfo"
    arguments = ["render", str(file), "-t", str(template), "-o", str(out)]
    assert cli.main([*arguments, "--set", f"usr_a=@{notes}"]) == 0
    assert out.read_text(encoding="utf-8") == "The Movie né "
    assert "no token nope" in capsys.readouterr().err

    assert cli.main(arguments) == 1
    assert "--force" in capsys.readouterr().err
    assert cli.main([*arguments, "--force"]) == 0

    template.write_text("one\n{% if %}", encoding="utf-8")
    assert cli.main([*arguments, "--force"]) == 1
    assert "line 2" in capsys.readouterr().err


def test_tmdb(make: Make, capsys: Output, monkeypatch: pytest.MonkeyPatch) -> None:
    file = str(make("Show.S02E03.1080p.WEB-DL.H.264-SRC.mkv"))
    assert cli.main(["rename", file, "--tmdb", "tv:1"]) == 1
    assert "TMDB_API_KEY" in capsys.readouterr().err

    asked: list[object] = []

    def fetch(tmdb_id: str, kind: MediaType, key: str, **more: object) -> MediaSearch:
        asked.extend((tmdb_id, kind, key, more["seasons"]))
        episode = {"seasonNumber": 2, "number": 3, "name": "The Third", "aired": ""}
        return MediaSearch(title="The Show", tvdb_data={"episodes": [episode]})

    monkeypatch.setattr(cli, "fetch", fetch)
    monkeypatch.setenv("TMDB_API_KEY", "key")
    assert cli.main(["rename", file, "--tmdb", "tv:1"]) == 0
    assert "-> The.Show.S02E03.The.Third." in capsys.readouterr().out
    assert asked == ["1", MediaType.SERIES, "key", {2}]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("603", (None, "603")),
        ("movie:603", (MediaType.MOVIE, "603")),
        (
            "https://www.themoviedb.org/tv/1396-breaking-bad?a=1",
            (MediaType.SERIES, "1396"),
        ),  # fmt: skip
    ],
)
def test_tmdb_references(text: str, expected: tuple[object, str]) -> None:
    assert parse_reference(text) == expected


def test_a_reference_that_is_none() -> None:
    with pytest.raises(TmdbError):
        parse_reference("the matrix")
