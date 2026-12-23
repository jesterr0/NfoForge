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
    draft_settings,
    label,
    read_form,
    save_changes,
)
from nfoforge.core.settings_text import HELP, LABELS, PATHS
from nfoforge.core.workflow.steps import libraries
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
    assert titles[:3] == ["General", "Tools", "Trackers"]
    fields = form.fields()
    assert "schema_version" not in fields
    assert "tracker.settings.last_used_img_host" not in fields
    assert fields["general.timeout"].kind == "integer"
    assert fields["screenshots.optimize_dl_url_images_percentage"].kind == "float"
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
    assert fields["screenshots.subtitle_color"].kind == "color"
    assert fields["template_settings.newline_sequence"].value == "\n"
    # nothing is left to be typed as JSON
    assert not [path for path, found in fields.items() if found.kind == "json"]


def test_small_sections_are_part_of_another(profile: Path) -> None:
    sections = {
        section.path: section for section in read_form("config", profile).sections
    }
    assert not {"api_keys", "disc_management", "release_notes"} & set(sections)
    assert "api_keys.tmdb_api_key" in [f.path for f in sections["general"].fields]
    assert [g.path for g in sections["movie_management"].groups] == ["disc_management"]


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
    for text in (LABELS, HELP, PATHS):
        for name in text:
            pattern = re.compile(re.escape(name).replace(r"\*", r"[^.]+"))
            assert any(pattern.fullmatch(path) for path in paths), name
    assert groups


def test_a_setting_nfoforge_no_longer_has_is_kept_but_not_shown(profile: Path) -> None:
    _set(profile, "general.nfo_forge_theme", "LIGHT")
    form = read_form("config", profile)
    every = [field.path for section in form.sections for field in section.walk()]
    assert len(every) == len(set(every))
    assert "general.nfo_forge_theme" not in every
    _save(profile, {"general.timeout": 90})
    assert ConfigManager("config", read_only=True).settings.general.timeout == 90
    kept = tomlkit.parse(profile.read_text(encoding="utf-8")).unwrap()
    assert kept["general"]["nfo_forge_theme"] == "LIGHT"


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
        },
    )
    assert sorted(outcome.changed) == [
        "general.media_search_mode",
        "general.timeout",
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


RULES = "global_management.title_clean_rules"
TOKENS = "user_tokens.tokens"
SITES = "image_hosts.chevereto_v4"
LIBRARIES = "libraries.instances"


def _token(name: str, value: str = "x", kind: str = "FileToken") -> dict[str, str]:
    return {"name": name, "value": value, "type": kind, "description": ""}


def _site(**values: object) -> dict[str, object]:
    return {"label": "Pics", "enabled": True, "base_url": "https://pics.test/"} | values


def test_changed_rules_are_marked_as_the_users_own(profile: Path) -> None:
    form = read_form("config", profile)
    rules = form.fields()[RULES]
    assert rules.kind == "rules" and rules.value == rules.default
    changed = [*rules.value, ["\\bpart\\b", "Pt[space]"]]
    saved = _save(profile, {RULES: changed})
    assert saved.form.fields()[RULES].value == changed
    management = ConfigManager("config", read_only=True).settings.global_management
    assert management.title_clean_rules_modified is True
    # back to what NfoForge comes with, they follow it again
    _save(profile, {RULES: rules.default})
    management = ConfigManager("config", read_only=True).settings.global_management
    assert management.title_clean_rules_modified is False


def test_user_tokens_are_rows(profile: Path) -> None:
    rows = [_token("usr_sig", "me"), _token("usr_thanks", "a\nb", "NfoToken")]
    saved = _save(profile, {TOKENS: rows})
    assert saved.form.fields()[TOKENS].value == rows
    tokens = ConfigManager("config", read_only=True).settings.user_tokens.tokens
    assert tokens["usr_thanks"][0] == "a\nb"
    assert _save(profile, {TOKENS: rows}).changed == []
    rows[0]["description"] = "  The group's\nsignature "
    del rows[1]["description"]  # a page from before there were any
    _save(profile, {TOKENS: rows})
    described = ConfigManager("config", read_only=True).settings.user_tokens
    assert described.descriptions == {"usr_sig": "The group's signature"}
    assert _save(profile, {TOKENS: []}).form.fields()[TOKENS].value == []


def test_a_sites_credentials_are_kept_but_never_sent(profile: Path) -> None:
    v3 = "image_hosts.chevereto_v3"
    _save(profile, {SITES: [_site(api_key="very-secret")]})
    _save(profile, {v3: [_site(label="Old", user="me", **{"password": "hunter2"})]})
    form = read_form("config", profile)
    site, old = form.fields()[SITES].value[0], form.fields()[v3].value[0]
    assert site["set"] == ["api_key"] and "api_key" not in site
    assert old["user"] == "me" and old["set"] == ["password"]
    text = json.dumps(form.as_dict()) + repr(form)
    assert "very-secret" not in text and "hunter2" not in text
    # changed without its key, which stays
    saved = _save(profile, {SITES: [{**site, "label": "New name"}]})
    assert saved.changed == [SITES]
    hosts = ConfigManager("config", read_only=True).settings.image_hosts
    assert hosts.chevereto_v4[0].label == "New name"
    assert hosts.chevereto_v4[0].api_key == "very-secret"
    assert hosts.chevereto_v4[0].instance_id == site["id"]
    # and cleared only when that is asked for
    _save(profile, {SITES: [{**site, "api_key": "", "enabled": False}]})
    hosts = ConfigManager("config", read_only=True).settings.image_hosts
    assert hosts.chevereto_v4[0].api_key == ""


def test_an_enc0re_keeps_its_token_and_what_is_turned_on(profile: Path) -> None:
    path = "enc0re.instances"
    row = _site(label="Group", api_key="pt_secret", claim=True)
    form = _save(profile, {path: [row]}).form
    (shown,) = form.fields()[path].value
    assert shown["claim"] is True and shown["set"] == ["api_key"]
    assert "pt_secret" not in json.dumps(form.as_dict()) + repr(form)
    _save(profile, {path: [{**shown, "label": "Ours"}]})
    ConfigManager("config").save()
    (kept,) = ConfigManager("config", read_only=True).settings.enc0re
    assert (kept.label, kept.api_key, kept.claim) == ("Ours", "pt_secret", True)


def test_there_can_be_several_radarrs(profile: Path) -> None:
    rows = [
        _site(label="Radarr", app="radarr", api_key="first-key"),
        _site(label="Radarr 4K", app="radarr", api_key="second-key"),
        _site(label="Sonarr", app="sonarr", enabled=False),
    ]
    form = _save(profile, {LIBRARIES: rows}).form
    first, second, _off = form.fields()[LIBRARIES].value
    assert (second["app"], second["set"]) == ("radarr", ["api_key"])
    assert "second-key" not in json.dumps(form.as_dict()) + repr(form)
    _save(profile, {LIBRARIES: [{**second, "label": "UHD"}, first]})

    # a full save writes them all back
    config = ConfigManager("config")
    config.save()
    kept = ConfigManager("config", read_only=True).settings
    assert [(x.label, x.api_key) for x in kept.libraries] == [
        ("UHD", "second-key"),
        ("Radarr", "first-key"),
    ]
    assert [(x.name, x.app) for x in libraries(kept)] == [
        ("UHD", "Radarr"),
        ("Radarr", "Radarr"),
    ]


def test_a_removed_site_is_forgotten_by_the_trackers(profile: Path) -> None:
    _save(profile, {SITES: [_site(api_key="k"), _site(label="Two", api_key="k")]})
    gone, stays = read_form("config", profile).fields()[SITES].value
    _set(
        profile,
        "tracker.settings.last_used_img_host",
        {
            "Aither": f"CHEVERETO_V4:{gone['id']}",
            "Blutopia": f"CHEVERETO_V4:{stays['id']}",
        },
    )
    _save(profile, {SITES: [stays]})
    document = tomlkit.parse(profile.read_text(encoding="utf-8")).unwrap()
    assert document["tracker"]["settings"]["last_used_img_host"] == {
        "Blutopia": f"CHEVERETO_V4:{stays['id']}"
    }


def test_a_draft_is_the_profile_with_its_changes_and_saves_nothing(
    profile: Path,
) -> None:
    before = profile.read_bytes()
    settings = draft_settings(
        "config", profile, {"movie_management.mvr_token": "{title_clean} test"}
    )
    assert settings.movie.filename_token.endswith(" test")
    assert profile.read_bytes() == before
    with pytest.raises(SettingsError):
        draft_settings(
            "config", profile, {"series_management.tvr_standard_episode_token": ""}
        )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"general.timeout": "ninety"}, "whole number"),
        ({"general.enable_plugins": 1}, "true or false"),
        ({"screenshots.crop_mode": "SIDEWAYS"}, "not one of"),
        ({"screenshots.subtitle_color": "yellow"}, "expected a color"),
        ({RULES: {"not": "a list"}}, "a pattern and a replacement"),
        ({RULES: [["a", "b"], ["(", "x"]]}, "rule 2: not a valid regular"),
        ({RULES: [["(a)", "\\2"]]}, "rule 1: not a valid regular"),
        ({RULES: [["", "x"]]}, "rule 1: fill in what to find"),
        ({TOKENS: [_token("mine")]}, "starts with usr_"),
        ({TOKENS: [_token("usr_a"), _token("usr_a")]}, "there twice"),
        ({TOKENS: [_token("usr_a", "one\ntwo")]}, "one line"),
        ({TOKENS: [_token("usr_a", "")]}, "has no value"),
        ({SITES: [{"id": "nope", "label": "x"}]}, "no site 'nope'"),
        ({SITES: [_site(base_url="ftp://x")]}, "starts with https://"),
        ({SITES: [_site()]}, "needs its API key"),
        ({LIBRARIES: [_site(api_key="k")]}, "the app is one of radarr"),
        ({LIBRARIES: [_site(app="radarr")]}, "needs its API key"),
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
            {"series_management.tvr_standard_episode_token": ""},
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


def test_a_trackers_banned_groups_are_a_list_of_names(profile: Path) -> None:
    path = "tracker.huno.banned_groups"
    found = read_form("config", profile).fields()[path]
    assert (found.kind, found.value) == ("words", [])
    saved = _save(profile, {path: ["ABC", " XY* ", "ABC"]})
    assert saved.form.fields()[path].value == ["ABC", "XY*"]
    for wrong in ("ABC", [1], [""], ["A,B"]):
        with pytest.raises(SettingsError):
            _save(profile, {path: wrong})


def test_a_torrent_client_shows_only_what_it_uses(profile: Path) -> None:
    fields = read_form("config", profile).fields()
    for client, unused in (
        ("deluge", {"port", "user"}),
        ("rtorrent", {"port", "user", "password"}),
        ("transmission", {"port", "user", "password"}),
    ):
        assert not unused & {
            path.rpartition(".")[2]
            for path in fields
            if path.startswith(f"torrent_client.{client}.")
        }
    assert "torrent_client.qbittorrent.port" in fields
