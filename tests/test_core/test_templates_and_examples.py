"""Editing NFO templates, and the example names the web UI shows."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from nfoforge.cli.main import main
from nfoforge.config.config import ConfigManager
from nfoforge.config.models import AppConfig
from nfoforge.config.paths import default_paths
from nfoforge.core import templates
from nfoforge.core.name_examples import clean_title, name_examples
from nfoforge.core.profile_settings import draft_settings
from nfoforge.enums.media_type import MediaType
from nfoforge.plugins.manager import PluginManager


@pytest.fixture(autouse=True)
def profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )
    beside = tmp_path / "beside_the_executable"
    beside.mkdir()
    monkeypatch.setattr("nfoforge.config.layout_apply.CURRENT_DIR", beside)
    assert main(["--no-input", "setup", "--no-import"], io.StringIO()) == 0
    return default_paths().user_configs / "config.toml"


@pytest.fixture
def settings(profile: Path) -> AppConfig:
    return ConfigManager("config", read_only=True).settings


def _draft(profile: Path, **changes: object) -> dict[str, str]:
    dotted = {key.replace("__", "."): value for key, value in changes.items()}
    return name_examples(draft_settings("config", profile, dotted), PluginManager())


def test_every_name_setting_has_an_example(profile: Path) -> None:
    examples = _draft(profile)
    assert len(examples) == 2 + 8 + 2
    assert all(examples.values())
    assert examples["movie_management.mvr_token"].endswith(".mkv")
    assert " " in examples["movie_management.mvr_title_token"]
    # a pack's folder has the range, one season's folder its own number
    assert "S01-S03" in examples["series_management.tvr_season_folder_token"]
    folder = examples["series_management.tvr_season_subfolder_token"]
    assert "S01" in folder and "S03" not in folder
    assert not folder.endswith(".mkv")


def test_an_example_follows_the_other_settings(profile: Path) -> None:
    key = "movie_management.mvr_title_token"
    token = {
        "movie_management__mvr_title_token": "{title_clean} {remux}{:opt=-:release_group}"
    }
    assert "REMUX" in _draft(profile, **token)[key]
    without = _draft(profile, **token, movie_management__mvr_parse_claim_remux=False)
    assert "REMUX" not in without[key]
    named = _draft(profile, **token, general__release_group="MINE")
    assert named[key].endswith("-MINE")


def test_the_rules_are_tried_on_a_title(profile: Path, settings: AppConfig) -> None:
    assert clean_title(settings, "Amélie & Co's") == "Amelie and Cos"


def test_templates_are_made_saved_and_taken_away(profile: Path) -> None:
    made = templates.create("mine", "one\r\ntwo")
    assert made.text == "one\ntwo" and templates.template_names() == ["mine"]
    with pytest.raises(templates.TemplateConflict):
        templates.create("mine", "")
    saved = templates.save("mine", "three", made.version)
    with pytest.raises(templates.TemplateConflict):
        templates.save("mine", "four", made.version)
    assert templates.read("mine").text == "three" and saved.version != made.version
    kept = templates.delete("mine")
    assert kept.read_text(encoding="utf-8") == "three"
    assert templates.template_names() == []
    with pytest.raises(templates.TemplateMissing):
        templates.read("mine")


@pytest.mark.parametrize(
    "name", ["", "  ", "../x", "a/b", "a\\b", ".x", "x.", "NUL", "a:b"]
)
def test_a_name_that_is_no_file_name_is_refused(name: str) -> None:
    with pytest.raises(templates.TemplateProblem):
        templates.create(name, "")
    assert templates.template_names() == []


def test_the_tokens_have_what_they_are(profile: Path) -> None:
    listed = {token["name"]: token for token in templates.tokens()}
    assert len(listed) == len(templates.tokens())
    assert listed["video_width"]["type"] == "FileToken"
    assert listed["resolution"]["type"] == "FileToken"
    assert listed["media_info"]["type"] == "NfoToken"
    assert all(token["description"] for token in listed.values())


@pytest.mark.parametrize("kind", [MediaType.MOVIE, MediaType.SERIES])
def test_the_starting_templates_preview_cleanly(
    kind: MediaType, settings: AppConfig
) -> None:
    found = templates.preview(templates.STARTERS[kind], kind, settings, PluginManager())
    assert found.error is None and found.unknown == []
    assert "Name" in found.output and "Notes given with the upload." in found.output


def test_a_preview_says_what_is_wrong(settings: AppConfig) -> None:
    def preview(text: str, **more: object) -> templates.Preview:
        return templates.preview(
            text, MediaType.MOVIE, settings, PluginManager(), **more
        )

    broken = preview("fine\n{% if %}")
    assert broken.error and broken.line == 2
    odd = preview("{{ resolutoin }} {{ resolution }}{{ prompt_why }}")
    assert odd.unknown == ["resolutoin"] and odd.prompts == ["prompt_why"]
    assert "2160p" in odd.output and "[prompt_why]" in odd.output
    assert (
        "because"
        in preview("{{ prompt_why }}", prompts={"prompt_why": "because"}).output
    )
    assert preview("  ").error is None


def test_a_template_cannot_reach_into_python(settings: AppConfig) -> None:
    for text in (
        "{{ ''.__class__.__mro__ }}",
        "{{ cycler.__init__.__globals__.os.getcwd() }}",
        "{{ nf_media_input_payload.__class__.__init__.__globals__ }}",
    ):
        found = templates.preview(text, MediaType.MOVIE, settings, PluginManager())
        assert found.error or not found.output.strip(), text
        assert "class" not in found.output and "D:" not in found.output
    reached = templates.preview(
        "{{ nf_media_search_payload.title }}",
        MediaType.MOVIE,
        settings,
        PluginManager(),
    )
    assert reached.output == "Movie Name"
