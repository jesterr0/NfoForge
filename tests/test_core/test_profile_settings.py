"""A profile's settings as a form, and saving a form's changes (the web UI's
Settings page)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import re

import pytest
import tomlkit

from nfoforge.cli.main import main
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.core.profile_settings import (
    SettingsConflict,
    SettingsError,
    label,
    read_form,
    save_changes,
)
from nfoforge.core.settings_text import DESKTOP_ONLY, HELP, LABELS, PATHS
from nfoforge.enums.tracker_selection import TrackerSelection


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


def _set(path: Path, dotted: str, value: object) -> None:
    document = tomlkit.parse(path.read_text(encoding="utf-8"))
    *tables, key = dotted.split(".")
    table = document
    for name in tables:
        table = table.setdefault(name, tomlkit.table())
    table[key] = value
    path.write_text(tomlkit.dumps(document), encoding="utf-8")


def _save(path: Path, changes: dict[str, object]):
    form = read_form("config", path)
    return save_changes("config", path, form.version, changes)


def test_labels() -> None:
    assert label("upload_enabled") == "Upload enabled"
    assert label("tmdb_api_key") == "TMDB API key"
    assert label("nfo_template") == "NFO template"


def test_the_form_follows_the_default(profile: Path) -> None:
    form = read_form("config", profile)
    assert form.problem is None
    titles = [section.title for section in form.sections]
    assert titles[:3] == ["General", "Tools", "API keys"]
    fields = form.fields()
    assert "schema_version" not in fields
    assert "tracker.settings.last_used_img_host" not in fields
    assert fields["general.timeout"].kind == "integer"
    assert fields["general.ui_scale_factor"].kind == "float"
    assert fields["general.enable_plugins"].kind == "bool"
    assert fields["template_settings.trim_blocks"].kind == "bool"
    # named choices are names, text choices their text
    crop = fields["screenshots.crop_mode"]
    assert crop.kind == "choice"
    assert crop.value in [c["value"] for c in crop.choices or ()]
    assert fields["general.media_search_mode"].value == "Movies & TV"
    # an inline table of settings is a group too
    assert (
        fields["torrent_client.qbittorrent.specific_params.auth_mode"].kind == "choice"
    )
    # a table of the user's own keys is JSON text
    assert fields["release_notes.notes"].kind == "json"


def test_every_tracker_has_its_name(profile: Path) -> None:
    form = read_form("config", profile)
    trackers = next(s for s in form.sections if s.path == "tracker")
    titles = [
        group.title for group in trackers.groups if group.path != "tracker.settings"
    ]
    assert sorted(titles) == sorted(str(tracker) for tracker in TrackerSelection)


def test_the_text_names_settings_that_exist(profile: Path) -> None:
    form = read_form("config", profile)
    paths = set(form.fields())
    groups = {f".{path}".rpartition(".")[0].removeprefix(".") for path in paths}
    for text in (LABELS, HELP, PATHS, dict.fromkeys(DESKTOP_ONLY, "")):
        for name in text:
            pattern = re.compile(re.escape(name).replace(r"\*", r"[^.]+"))
            assert any(pattern.fullmatch(path) for path in paths), name
    assert groups


def test_desktop_only_settings_are_shown_once(profile: Path) -> None:
    form = read_form("config", profile)
    every = [field.path for section in form.sections for field in section.walk()]
    assert len(every) == len(set(every))
    assert form.sections[-1].path == "desktop"
    assert {f.path for f in form.sections[-1].fields} == set(DESKTOP_ONLY)


def test_the_tracker_order_is_every_tracker_once(profile: Path) -> None:
    path = "tracker.settings.tracker_order"
    _set(profile, path, ["Aither", "Aither", "not a tracker"])
    form = read_form("config", profile)
    found = form.fields()[path]
    assert found.kind == "order" and found.value[0] == "Aither"
    assert sorted(found.value) == sorted(str(tracker) for tracker in TrackerSelection)
    with pytest.raises(SettingsError, match="every tracker once"):
        save_changes("config", profile, form.version, {path: ["Aither"]})
    order = list(reversed(found.value))
    saved = save_changes("config", profile, form.version, {path: order})
    assert saved.form.fields()[path].value == order


def test_credentials_are_never_in_the_form(profile: Path) -> None:
    _set(profile, "tracker.aither.api_key", "very-secret")
    _set(
        profile,
        "torrent_client.transmission.host",
        "http://me:hunter2@box:9091/transmission/rpc",
    )
    form = read_form("config", profile)
    fields = form.fields()
    key = fields["tracker.aither.api_key"]
    assert (key.kind, key.value, key.set) == ("secret", "", True)
    assert fields["tracker.blutopia.api_key"].set is False
    host = fields["torrent_client.transmission.host"]
    assert (host.kind, host.value) == ("secret", "")
    # a user name is not a credential here, and the placeholder URL is shown
    assert fields["torrent_client.qbittorrent.user"].kind == "text"
    assert fields["torrent_client.rtorrent.host"].kind == "text"
    text = json.dumps(form.as_dict())
    assert "very-secret" not in text and "hunter2" not in text


def test_save_writes_the_change_and_keeps_a_copy(profile: Path) -> None:
    before = profile.read_bytes()
    outcome = _save(
        profile,
        {
            "general.timeout": 90,
            "screenshots.crop_mode": "MANUAL",
            "general.media_search_mode": "TV only",
            "torrent_client.qbittorrent.specific_params.category": "movies",
            "release_notes.notes": json.dumps({"first": "a note"}),
        },
    )
    assert sorted(outcome.changed) == [
        "general.media_search_mode",
        "general.timeout",
        "release_notes.notes",
        "screenshots.crop_mode",
        "torrent_client.qbittorrent.specific_params.category",
    ]
    assert outcome.backup is not None and outcome.backup.read_bytes() == before
    text = profile.read_text(encoding="utf-8")
    assert 'crop_mode = "MANUAL" # one of:' in text
    config = ConfigManager("config", read_only=True)
    assert config.settings.general.timeout == 90
    assert outcome.form.fields()["general.timeout"].value == 90


def test_an_unchanged_save_writes_nothing(profile: Path) -> None:
    form = read_form("config", profile)
    timeout = form.fields()["general.timeout"].value
    outcome = save_changes(
        "config", profile, form.version, {"general.timeout": timeout}
    )
    assert outcome.changed == [] and outcome.backup is None


def test_a_secret_is_kept_unless_sent(profile: Path) -> None:
    _set(profile, "tracker.aither.api_key", "old-key")
    _save(profile, {"tracker.aither.source": "ATH"})
    assert (
        ConfigManager("config", read_only=True).settings.trackers.aither.api_key
        == "old-key"
    )
    _save(profile, {"tracker.aither.api_key": "new-key"})
    assert (
        ConfigManager("config", read_only=True).settings.trackers.aither.api_key
        == "new-key"
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"general.timeout": "ninety"}, "whole number"),
        ({"general.enable_plugins": 1}, "true or false"),
        ({"screenshots.crop_mode": "SIDEWAYS"}, "not one of"),
        ({"release_notes.notes": "{not json"}, "not valid JSON"),
        ({"general.nope": 1}, "Unknown settings"),
    ],
)
def test_wrong_values_are_refused(
    profile: Path, change: dict[str, object], message: str
) -> None:
    before = profile.read_bytes()
    with pytest.raises(SettingsError, match=message):
        _save(profile, change)
    assert profile.read_bytes() == before


def test_a_change_that_would_not_load_is_refused(profile: Path) -> None:
    before = profile.read_bytes()
    with pytest.raises(SettingsError, match="would not load"):
        _save(
            profile,
            {"global_management.title_clean_rules": json.dumps({"not": "a list"})},
        )
    assert profile.read_bytes() == before


def test_a_file_changed_since_reading_is_a_conflict(profile: Path) -> None:
    form = read_form("config", profile)
    _set(profile, "general.timeout", 30)
    with pytest.raises(SettingsConflict):
        save_changes("config", profile, form.version, {"general.timeout": 45})


def test_a_profile_that_does_not_load_can_be_fixed(profile: Path) -> None:
    _set(profile, "general.timeout", "soon")
    form = read_form("config", profile)
    assert form.problem
    outcome = save_changes("config", profile, form.version, {"general.timeout": 60})
    assert outcome.form.problem is None


def test_not_toml_is_an_error(profile: Path) -> None:
    profile.write_text("not = [toml", encoding="utf-8")
    with pytest.raises(SettingsError, match="not valid TOML"):
        read_form("config", profile)
