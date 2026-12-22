"""A profile spells its choice settings by name: ``crop_mode = "AUTO"``.

The code past the load works with the enum's number, as it always has; only
the file changes, so someone editing it by hand can read and write it.
"""

from collections.abc import Iterator, Mapping
from pathlib import Path
import shutil
from typing import Any, cast

import pytest
import tomlkit

from nfoforge.config.choices import (
    CHOICE_SETTINGS,
    FLAG_SETTINGS,
    choice_for,
    read_choices,
    spell_choices,
)
from nfoforge.config.codec import TomlConfigCodec
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import ConfigPaths
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.enums.url_type import URLType
from nfoforge.exceptions import ConfigError
from tests.test_config.config_tree import build_config_paths

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_dependency_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )


@pytest.fixture
def paths(tmp_path: Path) -> ConfigPaths:
    return build_config_paths(tmp_path)


def _profile(paths: ConfigPaths, name: str = "main") -> Path:
    return paths.user_configs / f"{name}.toml"


def _set(path: Path, section: str, key: str, value: object) -> None:
    document = tomlkit.parse(path.read_text(encoding="utf-8"))
    table = document
    for name in section.split("."):
        table = table[name]
    table[key] = value
    path.write_text(tomlkit.dumps(document), encoding="utf-8")


# --------------------------------------------------------------------------
# the registry
# --------------------------------------------------------------------------
def _default_document() -> tomlkit.TOMLDocument:
    default = Path(__file__).parents[2] / "assets/config/defaults/default_config.toml"
    return tomlkit.parse(default.read_text(encoding="utf-8"))


def _paths(table: Mapping[str, Any], prefix: tuple[str, ...] = ()) -> Iterator[str]:
    for key, value in table.items():
        if isinstance(value, Mapping):
            yield from _paths(cast("Mapping[str, Any]", value), (*prefix, key))
        else:
            yield ".".join((*prefix, key))


def _pattern_of(path: str) -> str | None:
    parts = path.split(".")
    return next(
        (
            pattern
            for pattern in CHOICE_SETTINGS
            if len(pattern.split(".")) == len(parts)
            and all(
                a in ("*", b) for a, b in zip(pattern.split("."), parts, strict=True)
            )
        ),
        None,
    )


def test_every_registered_setting_is_in_the_packaged_default() -> None:
    paths = list(_paths(_default_document().unwrap()))
    found = {pattern for path in paths if (pattern := _pattern_of(path))}

    assert found == set(CHOICE_SETTINGS)
    assert FLAG_SETTINGS <= set(paths)
    assert all(choice_for(path) for path in paths if _pattern_of(path))


def test_the_packaged_default_holds_a_valid_number_for_every_choice() -> None:
    document = _default_document()
    spelled = tomlkit.parse(tomlkit.dumps(document))
    spell_choices(spelled)
    read_choices(spelled)

    assert spelled.unwrap() == document.unwrap()


# --------------------------------------------------------------------------
# spelling and reading
# --------------------------------------------------------------------------
def test_a_choice_is_written_by_name_with_its_choices() -> None:
    written = TomlConfigCodec.dumps(
        {"screenshots": {"crop_mode": 2}, "template_settings": {"trim_blocks": 1}}
    )

    assert 'crop_mode = "AUTO" # one of: DISABLED, AUTO, MANUAL' in written
    assert "trim_blocks = true" in written


def test_writing_leaves_the_document_itself_alone() -> None:
    document = tomlkit.parse("[screenshots]\ncrop_mode = 2\n")

    TomlConfigCodec.dumps(document)

    assert document["screenshots"]["crop_mode"] == 2


def test_every_tracker_url_type_is_spelled() -> None:
    written = TomlConfigCodec.dumps(
        {"tracker": {"aither": {"url_type": 2}, "lst": {"url_type": 1}}}
    )

    assert written.count('url_type = "') == 2
    assert 'url_type = "HTML"' in written


@pytest.mark.parametrize(
    "value", ["AUTO", "auto", "Automatic", " automatic ", 2], ids=repr
)
def test_a_choice_is_read_by_name_label_or_old_number(value: object) -> None:
    document = {"screenshots": {"crop_mode": value}}

    read_choices(document)

    assert document["screenshots"]["crop_mode"] == Cropping.AUTO.value


def test_a_label_with_spaces_is_read() -> None:
    document = {"screenshots": {"ss_mode": "Advanced Comparison"}}

    read_choices(document)

    assert document["screenshots"]["ss_mode"] == ScreenShotMode.ADV_SS_COMP.value


def test_a_misspelled_choice_names_the_setting_and_its_choices() -> None:
    document = {"screenshots": {"crop_mode": "AUTOO"}}

    with pytest.raises(ConfigError) as error:
        read_choices(document)

    assert str(error.value) == (
        "Invalid value at screenshots.crop_mode: 'AUTOO' is not one of "
        "DISABLED, AUTO, MANUAL"
    )


def test_a_number_no_choice_has_is_refused() -> None:
    with pytest.raises(ConfigError, match="tracker.aither.url_type: 9"):
        read_choices({"tracker": {"aither": {"url_type": 9}}})


# --------------------------------------------------------------------------
# a profile on disk
# --------------------------------------------------------------------------
def test_a_new_profile_is_written_with_names(paths: ConfigPaths) -> None:
    ConfigManager("main", paths)

    text = _profile(paths).read_text(encoding="utf-8")

    assert 'crop_mode = "AUTO"' in text
    assert 'url_type = "BBCODE"' in text
    assert "lstrip_blocks = true" in text
    assert "schema_version = 15" in text


def test_a_hand_edited_name_loads(paths: ConfigPaths) -> None:
    ConfigManager("main", paths)
    _set(_profile(paths), "screenshots", "crop_mode", "manual")
    _set(_profile(paths), "tracker.aither", "url_type", "Html")
    _set(_profile(paths), "template_settings", "trim_blocks", False)

    settings = ConfigManager("main", paths, read_only=True).settings

    assert settings.screenshots.crop_mode is Cropping.MANUAL
    assert settings.trackers.aither.url_type is URLType.HTML
    assert settings.templates.trim_blocks is False


def test_a_hand_edited_typo_stops_the_profile_loading(paths: ConfigPaths) -> None:
    ConfigManager("main", paths)
    _set(_profile(paths), "screenshots", "crop_mode", "AUTOO")

    with pytest.raises(ConfigError, match="'AUTOO' is not one of DISABLED"):
        ConfigManager("main", paths, read_only=True)


def test_a_schema_13_profile_is_upgraded_to_names(paths: ConfigPaths) -> None:
    ConfigManager("main", paths)
    shutil.copy(FIXTURES / "schema13_config.toml", _profile(paths, "old"))

    manager = ConfigManager("old", paths)

    text = _profile(paths, "old").read_text(encoding="utf-8")
    assert "schema_version = 15" in text
    assert 'ss_mode = "BASIC_SS_GEN"' in text
    assert manager.settings.screenshots.mode is ScreenShotMode.BASIC_SS_GEN


def test_a_file_name_colon_takes_only_its_three_choices() -> None:
    written = TomlConfigCodec.dumps(
        {"movie_management": {"mvr_colon_replace_filename": 1}}
    )
    assert "# one of: KEEP, DELETE, REPLACE_WITH_DASH\n" in written

    with pytest.raises(
        ConfigError, match="is not one of KEEP, DELETE, REPLACE_WITH_DASH$"
    ):
        read_choices(
            {
                "movie_management": {
                    "mvr_colon_replace_filename": "REPLACE_WITH_SPACE_DASH"
                }
            }
        )
