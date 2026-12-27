"""A profile's settings as a form, and saving a form's changes back.

What the web UI's Settings page edits. The
form follows the packaged default profile: every table there is a group, every
value a field typed by the default's value. The lists a user adds to have
kinds of their own, sent and saved whole: the title clean-up rules ("rules"),
the user tokens ("tokens"), and the Chevereto sites and the Radarrs, Sonarrs
and Scryers ("sites"). What the file has beyond the default stays as it is.

Credentials are write-only: a form says whether one is filled in, never what
it is, and a save leaves it alone unless it sends a new one. The same way the
read-only pages never show one.

Saving works on the file's own text (`tomlkit`), so comments and order stay
as they were. A change is refused unless the whole profile would still load
(the check `config edit` runs after the editor closes), and unless the file is
unchanged since the form was read: `config edit` may have
written it meanwhile. The original is copied into ``old_configs`` first.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, MutableMapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum, StrEnum
import hashlib
import json
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

import tomlkit
from tomlkit.exceptions import ParseError
from tomlkit.items import InlineTable

from nfoforge.config.choices import FLAG_SETTINGS, choice_for, find_choice
from nfoforge.config.codec import TomlConfigCodec
from nfoforge.config.config import ConfigManager
from nfoforge.config.migrations import document_version
from nfoforge.config.models import AppConfig
from nfoforge.config.operations import LIBRARIES
from nfoforge.config.persistence import atomic_write_text
from nfoforge.config.presets import parse_presets
from nfoforge.core.settings_text import (
    GROUP_TITLES,
    HELP,
    LABELS,
    PATHS,
    TRACKER_TABLES,
    short_key,
    text_for,
)
from nfoforge.enums.media_search_mode import MediaSearchMode
from nfoforge.enums.token_replacer import FILENAME_COLON_OPTIONS
from nfoforge.enums.torrent_client import QBittorrentAuthMode, QBittorrentSavePathMode
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import ConfigError
from nfoforge.packages.custom_types import ImageHostRef
from nfoforge.utils.secret_redaction import CREDENTIAL_FIELD_NAMES
from nfotokens.tokens import TITLE_CLEAN_REPLACE_DEF, TokenSelection


class SettingsError(Exception):
    """A change that cannot be saved; the message says why."""


class SettingsConflict(SettingsError):
    """The file changed on disk since the form was read."""


# settings held as the enum's own text rather than a name (`choices.py` covers
# the named ones)
TEXT_CHOICES: Mapping[str, type[StrEnum]] = {
    "general.media_search_mode": MediaSearchMode,
    "torrent_client.qbittorrent.specific_params.auth_mode": QBittorrentAuthMode,
    "torrent_client.qbittorrent.specific_params.save_path_mode": QBittorrentSavePathMode,
}

# credentials a form never shows; a user name is not one here (the export
# blanks it because a bundle is shared, a form is not)
SECRET_KEYS = CREDENTIAL_FIELD_NAMES - {"user", "username", "api_user"}

# the app's own bookkeeping, and settings it keeps but no longer reads
HIDDEN = frozenset(
    {
        "schema_version",
        "urls",
        "tracker.settings.last_used_img_host",
        # follows from the rules: see `_place_change`
        "global_management.title_clean_rules_modified",
        # each host's own address, not one to change
        *(
            f"image_hosts.{host}.base_url"
            for host in ("image_bb", "image_box", "only_image", "pixhost", "lensdump")
        ),
        # Deluge has no user names, and all three take the port in the address;
        # the last two take the login there too
        "torrent_client.deluge.port",
        "torrent_client.deluge.user",
        *(
            f"torrent_client.{client}.{key}"
            for client in ("rtorrent", "transmission")
            for key in ("port", "user", "password")
        ),
        # notes for one release: given to the run that uploads it
        "release_notes",
    }
)

# rTorrent and Transmission carry their login in the URL: `scheme://user:pass@`
_URL_LOGIN = re.compile(r"(?i)^[a-z][a-z0-9+.-]*://(?P<login>[^/?#@]*)@")
_URL_LOGIN_FIELDS = frozenset({"host", "base_url"})
_URL_LOGIN_PLACEHOLDER = "<user>:<password>"

_TRACKER_ORDER = "tracker.settings.tracker_order"
_LAST_IMAGE_HOSTS = "tracker.settings.last_used_img_host"
_TITLE_RULES = "global_management.title_clean_rules"
_TITLE_RULES_MODIFIED = "global_management.title_clean_rules_modified"
_USER_TOKENS = "user_tokens.tokens"
_BANNED_GROUPS = ".banned_groups"
_LIBRARIES = "libraries.instances"
_ENC0RE = "enc0re.instances"
_NEWLINE = "template_settings.newline_sequence"
# what Jinja takes
_LINE_ENDINGS = {"\n": "LF (Linux, macOS)", "\r\n": "CRLF (Windows)", "\r": "CR"}

# the sites a user adds: what each one has besides a name and an address
_SITES: Mapping[str, tuple[str, ...]] = {
    "image_hosts.chevereto_v3": ("user", "password"),
    "image_hosts.chevereto_v4": ("api_key",),
    _LIBRARIES: ("app", "api_key"),
    _ENC0RE: ("api_key",),
}
# and what is on or off for each
_SITE_SWITCHES: Mapping[str, tuple[str, ...]] = {_ENC0RE: ("claim",)}
_SITE_LABELS = {
    "user": "user name",
    "password": "password",
    "api_key": "API key",
    "app": "app",
}

_USER_TOKEN_NAME = re.compile(r"usr_[a-z_]+")
_COLOR = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")

# sections too small to stand alone, shown as part of another: its fields after
# the other's own, or as a group there
_FOLDED: Mapping[str, tuple[str, bool]] = {
    "api_keys": ("general", False),
    "disc_management": ("movie_management", True),
}

SECTION_TITLES: Mapping[str, str] = {
    "general": "General",
    "dependencies": "Tools",
    "api_keys": "API keys",
    "tracker": "Trackers",
    "libraries": "Radarr, Sonarr and Scryer",
    "enc0re": "Enc0re",
    "torrent_client": "Torrent clients",
    "watch_folder": "Watch folder",
    "movie_management": "Movies",
    "disc_management": "Discs",
    "series_management": "Series",
    "global_management": "Naming rules",
    "user_tokens": "User tokens",
    "screenshots": "Screenshots",
    "image_hosts": "Image hosts",
    "plugins": "Plugins",
    "template_settings": "Templates",
}

# kept in capitals when a key becomes a label
_UPPER = frozenset(
    {
        "api",
        "bhd",
        "cx",
        "dv",
        "fa",
        "hdr",
        "id",
        "imdb",
        "mvr",
        "nfo",
        "ptp",
        "rss",
        "ss",
        "tl",
        "tmdb",
        "tvdb",
        "tvr",
        "ui",
        "url",
        "urls",
        "utp",
    }
)


def label(key: str) -> str:
    """``upload_enabled`` -> "Upload enabled"; ``tmdb_api_key`` -> "TMDB API key"."""
    words = [
        word.upper() if word in _UPPER else word for word in key.split("_") if word
    ]
    if not words:
        return key
    first = words[0]
    return " ".join([first[:1].upper() + first[1:], *words[1:]])


@dataclass(slots=True)
class Field:
    path: str
    key: str
    label: str
    kind: str
    """bool, integer, float, text, choice, secret, color, order, words, rules,
    tokens, sites or json."""
    value: Any = None
    choices: list[dict[str, str]] | None = None
    set: bool | None = None
    """For a secret: whether it is filled in."""
    help: str | None = None
    browse: str | None = None
    """For a path on the server: "file" or "folder"."""
    default: Any = None
    """For the clean-up rules: the ones NfoForge comes with."""
    found: str | None = None
    """For a tool left empty: the one NfoForge found and uses."""
    stored: Any = field(default=None, repr=False)
    """For the sites: the table as the file holds it, credentials and all.
    Never sent."""

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "path": self.path,
            "key": self.key,
            "label": self.label,
            "kind": self.kind,
            "value": self.value,
        }
        if self.choices is not None:
            out["choices"] = self.choices
        if self.set is not None:
            out["set"] = self.set
        if self.help is not None:
            out["help"] = self.help
        if self.browse is not None:
            out["browse"] = self.browse
        if self.default is not None:
            out["default"] = self.default
        if self.found is not None:
            out["found"] = self.found
        return out


@dataclass(slots=True)
class Group:
    path: str
    title: str
    fields: list[Field] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "title": self.title,
            "fields": [f.as_dict() for f in self.fields],
            "groups": [g.as_dict() for g in self.groups],
        }

    def walk(self) -> list[Field]:
        found = list(self.fields)
        for group in self.groups:
            found.extend(group.walk())
        return found


@dataclass(slots=True)
class SettingsForm:
    profile: str
    path: Path
    version: str
    """Names the file's contents; a save must send it back."""
    sections: list[Group]
    problem: str | None
    """Why the profile does not load as it is, or None."""

    def fields(self) -> dict[str, Field]:
        return {f.path: f for section in self.sections for f in section.walk()}

    def as_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "path": str(self.path),
            "version": self.version,
            "problem": self.problem,
            "sections": [s.as_dict() for s in self.sections],
        }


def version_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _plain(value: Any) -> Any:
    if hasattr(value, "unwrap"):
        return value.unwrap()
    return value


def _choice_list(path: str) -> tuple[list[dict[str, str]], Sequence[Enum]] | None:
    if path.endswith("_colon_replace_filename"):
        # what each does to a file name, where a space becomes a dot
        members = [member for member, _ in FILENAME_COLON_OPTIONS]
        return [
            {"value": member.name, "label": text}
            for member, text in FILENAME_COLON_OPTIONS
        ], members
    if (named := choice_for(path)) is not None:
        return [{"value": m.name, "label": str(m)} for m in named], named
    if (text := TEXT_CHOICES.get(path)) is not None:
        return [{"value": m.value, "label": m.value} for m in text], tuple(text)
    return None


def _choice_value(path: str, raw: Any) -> str | None:
    """The form's value for a choice: its name, or a text choice's text."""
    if choice_for(path) is not None:
        member = find_choice(choice_for(path) or (), raw)
        return member.name if member else None
    enum = TEXT_CHOICES[path]
    try:
        return enum(_plain(raw)).value
    except ValueError:
        return None


def _is_secret(key: str, value: Any) -> bool:
    """A credential by its name, or a URL with a real login in it."""
    if key.casefold() in SECRET_KEYS:
        return True
    if key.casefold() in _URL_LOGIN_FIELDS and isinstance(value, str):
        match = _URL_LOGIN.match(value)
        return bool(match) and match.group("login") != _URL_LOGIN_PLACEHOLDER
    return False


def _new_field(path: str, key: str, kind: str) -> Field:
    return Field(
        path=path,
        key=key,
        label=text_for(LABELS, path) or label(short_key(key)),
        kind=kind,
        help=text_for(HELP, path),
        browse=PATHS.get(path),
    )


def _field(path: str, key: str, default: Any, value: Any) -> Field:
    default = _plain(default)
    value = _plain(value)
    found = _new_field(path, key, "text")
    if path == _NEWLINE:
        found.kind = "choice"
        found.choices = [
            {"value": text, "label": name} for text, name in _LINE_ENDINGS.items()
        ]
        found.value = value if value in _LINE_ENDINGS else None
    elif (listed := _choice_list(path)) is not None:
        found.kind = "choice"
        found.choices = listed[0]
        found.value = _choice_value(path, value)
    elif path == _TRACKER_ORDER:
        found.kind = "order"
        found.value = _whole_order(value)
    elif path.endswith(_BANNED_GROUPS):
        found.kind = "words"
        found.value = [str(item) for item in value or ()]
    elif path == _TITLE_RULES:
        found.kind = "rules"
        found.value = _rules(value)
        found.default = _rules(TITLE_CLEAN_REPLACE_DEF)
    elif path in FLAG_SETTINGS or isinstance(default, bool):
        found.kind = "bool"
        found.value = bool(value) if isinstance(value, (bool, int)) else value
    elif isinstance(default, int):
        found.kind = "integer"
        found.value = value
    elif isinstance(default, float):
        found.kind = "float"
        found.value = value
    elif isinstance(default, str) and _is_secret(key, value):
        # a URL that holds a login is shown as no more than "set", like a key
        found.kind = "secret"
        found.value = ""
        found.set = bool(value)
    elif isinstance(default, str):
        if key.endswith("_color"):
            found.kind = "color"
        found.value = value
    else:
        found.kind = "json"
        found.value = json.dumps(value, indent=2, ensure_ascii=False, default=str)
    return found


def _whole_order(value: Any) -> list[str]:
    """The order as loading the profile reads it: the trackers it names, then
    those it leaves out."""
    names = [str(tracker) for tracker in TrackerSelection]
    listed = value if isinstance(value, list) else []
    known = list(dict.fromkeys(name for name in listed if name in names))
    return [*known, *(name for name in names if name not in known)]


def _rules(value: Any) -> list[list[str]]:
    rows = value if isinstance(value, list) else []
    return [
        [str(row[0]), str(row[1])]
        for row in rows
        if isinstance(row, (list, tuple)) and len(row) == 2
    ]


def _user_tokens(value: Any) -> list[dict[str, str]]:
    table = value if isinstance(value, Mapping) else {}
    return [
        {
            "name": str(name),
            "value": str(row[0]),
            "type": str(row[1]),
            "description": str(row[2]) if len(row) > 2 else "",
        }
        for name, row in table.items()
        if isinstance(row, (list, tuple)) and len(row) in (2, 3)
    ]


def _sites(path: str, value: Any) -> list[dict[str, Any]]:
    """The sites without their credentials: `set` names the ones filled in."""
    found = []
    for site_id, table in (value if isinstance(value, Mapping) else {}).items():
        if not isinstance(table, Mapping):
            continue
        site: dict[str, Any] = {
            "id": str(site_id),
            "label": str(table.get("label", "")),
            "enabled": bool(table.get("enabled", False)),
            "base_url": str(table.get("base_url", "")),
        }
        secrets = [key for key in _SITES[path] if key in SECRET_KEYS]
        for key in _SITES[path]:
            if key not in secrets:
                site[key] = str(table.get(key, ""))
        for key in _SITE_SWITCHES.get(path, ()):
            site[key] = bool(table.get(key, False))
        site["set"] = [key for key in secrets if table.get(key)]
        found.append(site)
    return found


def _own_table(path: str, key: str, value: Any) -> Field:
    """A table the default leaves empty: its keys are the user's own."""
    plain = _plain(value) if isinstance(value, Mapping) else {}
    if path == _USER_TOKENS:
        found = _new_field(path, key, "tokens")
        found.value = _user_tokens(plain)
    elif path in _SITES:
        found = _new_field(path, key, "sites")
        found.value = _sites(path, plain)
        found.stored = plain
    else:
        found = _new_field(path, key, "json")
        found.value = json.dumps(plain, indent=2, ensure_ascii=False, default=str)
    return found


def _group(
    path: str, title: str, defaults: Mapping[str, Any], current: Mapping[str, Any]
) -> Group:
    group = Group(path=path, title=title)
    for key, default in defaults.items():
        child = f"{path}.{key}" if path else key
        if child in HIDDEN:
            continue
        value = current.get(key, default) if isinstance(current, Mapping) else default
        if isinstance(default, Mapping) and default:
            group.groups.append(
                _group(
                    child,
                    text_for(GROUP_TITLES, child) or label(key),
                    default,
                    value if isinstance(value, Mapping) else default,
                )
            )
        elif isinstance(default, Mapping):
            group.fields.append(_own_table(child, key, value))
        else:
            group.fields.append(_field(child, key, default, value))
    return group


def _fold(sections: list[Group]) -> list[Group]:
    by_path = {section.path: section for section in sections}
    for path, (into, as_group) in _FOLDED.items():
        small, target = by_path.get(path), by_path.get(into)
        if small is None or target is None:
            continue
        if as_group:
            target.groups.append(small)
        else:
            target.fields.extend(small.fields)
            target.groups.extend(small.groups)
        sections.remove(small)
    return sections


def _defaults(validator: ConfigManager) -> MutableMapping[str, Any]:
    return tomlkit.parse(validator.paths.default_config.read_text(encoding="utf-8"))


def _load_problem(
    validator: ConfigManager, document: MutableMapping[str, Any]
) -> str | None:
    try:
        validator.validate_profile_document(
            tomlkit.parse(TomlConfigCodec.dumps(document))
        )
    except Exception as error:
        return str(error) or type(error).__name__
    return None


def _read(path: Path) -> tuple[bytes, MutableMapping[str, Any]]:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise SettingsError(f"Could not read {path}: {error}") from error
    try:
        return data, tomlkit.parse(data.decode("utf-8"))
    except (UnicodeError, ParseError) as error:
        raise SettingsError(
            f"{path.name} is not valid TOML ({error}). Fix it with: nfoforge config edit"
        ) from error


_FORMS: dict[tuple[str, Path, Path], SettingsForm] = {}
"""The form each profile's file made last. Parsing and checking the file is
nearly all of the work, and it is read far more often than it changes."""


def read_form(
    profile: str, path: Path, validator: ConfigManager | None = None
) -> SettingsForm:
    """The profile at `path` as a form, the caller's own to change. Raises
    `SettingsError` when the file is not TOML at all: there is nothing to fill
    a form from."""
    validator = validator or ConfigManager.validator()
    key = (profile, path, validator.paths.default_config)
    try:
        version = version_of(path.read_bytes())
    except OSError as error:
        raise SettingsError(f"Could not read {path}: {error}") from error
    form = _FORMS.get(key)
    if form is None or form.version != version:
        form = _FORMS[key] = _make_form(profile, path, validator)
    return deepcopy(form)


def _make_form(profile: str, path: Path, validator: ConfigManager) -> SettingsForm:
    data, document = _read(path)
    try:
        written_by = document_version(document)
    except (TypeError, ValueError):
        written_by = None  # reported as the load problem
    if written_by is not None and written_by < TomlConfigCodec.SCHEMA_VERSION:
        raise SettingsError(
            f"Profile '{profile}' was written by an older NfoForge and needs "
            "upgrading first. Run: nfoforge setup"
        )
    defaults = _defaults(validator)
    problem = _load_problem(validator, document)
    # plain values: nothing here is written back, and they are quicker to read
    plain = _plain(defaults)
    merged = TomlConfigCodec.merge_defaults(_plain(document), deepcopy(plain))
    sections = []
    for key, default in plain.items():
        if key in HIDDEN or not isinstance(default, Mapping):
            continue
        current = merged.get(key, default)
        section = _group(key, SECTION_TITLES.get(key, label(key)), default, current)
        if section.fields or section.groups:
            sections.append(section)
    return SettingsForm(
        profile=profile,
        path=path,
        version=version_of(data),
        sections=_fold(sections),
        problem=problem,
    )


def offer_plugins(
    form: SettingsForm, choices: Mapping[str, Sequence[tuple[str, str]]]
) -> None:
    """Turn the plugin slots from text into a pick of the loaded plugins
    (`listings.plugin_choices`). One that is picked but not loaded stays
    listed, so opening the form never changes it."""
    fields = form.fields()
    for slot, plugins in choices.items():
        found = fields.get(f"plugins.{slot}")
        if found is None:
            continue
        found.kind = "choice"
        found.choices = [
            {"value": "", "label": "None"},
            *({"value": plugin_id, "label": title} for plugin_id, title in plugins),
        ]
        if found.value not in [choice["value"] for choice in found.choices]:
            found.choices.append(
                {"value": found.value, "label": f"{found.value} (not loaded)"}
            )


def offer_tools(form: SettingsForm, tools: object) -> None:
    """Say which tool is in use where the profile names none. Only shown: saving
    the path would tie the profile to this machine."""
    for path, found in form.fields().items():
        section, _, key = path.partition(".")
        if section != "dependencies" or found.browse is None or found.value:
            continue
        if in_use := getattr(tools, key, None):
            found.found = str(in_use)


def offer_templates(form: SettingsForm, names: Sequence[str]) -> None:
    """Turn each tracker's NFO template from text into a pick of the template
    files. One that is picked but gone stays listed, named as missing."""
    for path, found in form.fields().items():
        if not path.endswith(".nfo_template"):
            continue
        found.kind = "choice"
        found.choices = [
            {"value": "", "label": "None"},
            *({"value": name, "label": name} for name in names),
        ]
        if found.value and found.value not in names:
            found.choices.append(
                {"value": found.value, "label": f"{found.value} (no such template)"}
            )


def offer_presets(form: SettingsForm, names: Sequence[str]) -> None:
    """Turn the preset for new releases from text into a pick of the profile's."""
    found = form.fields().get("general.release_folder_preset")
    if found is None:
        return
    found.kind = "choice"
    found.choices = [
        {"value": "", "label": "None"},
        *({"value": name, "label": name} for name in names),
    ]
    if found.value and found.value not in names:
        found.choices.append(
            {"value": found.value, "label": f"{found.value} (no such preset)"}
        )


def _convert_rules(name: str, value: Any) -> list[list[str]]:
    if not isinstance(value, list) or not all(
        isinstance(row, list)
        and len(row) == 2
        and all(isinstance(cell, str) for cell in row)
        for row in value
    ):
        raise SettingsError(f"{name}: expected a pattern and a replacement in each row")
    for number, (pattern, replacement) in enumerate(value, 1):
        if replacement == "[unidecode]":
            continue
        if not pattern:
            raise SettingsError(f"{name}, rule {number}: fill in what to find")
        try:
            re.sub(
                pattern,
                replacement.replace("[remove]", "").replace("[space]", " "),
                "",
            )
            re.compile(pattern)
        except re.error as error:
            raise SettingsError(
                f"{name}, rule {number}: not a valid regular expression ({error})"
            ) from None
    return value


def _convert_user_tokens(name: str, value: Any) -> dict[str, list[str]]:
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise SettingsError(f"{name}: expected a list of tokens")
    tokens: dict[str, list[str]] = {}
    for row in value:
        token, text, kind = (str(row.get(key, "")) for key in ("name", "value", "type"))
        if not _USER_TOKEN_NAME.fullmatch(token):
            raise SettingsError(
                f"{name}: {token or 'a token with no name'}: a name starts with usr_ "
                "and has only lowercase letters and underscores"
            )
        if token in tokens:
            raise SettingsError(f"{name}: {token} is there twice")
        if not text:
            raise SettingsError(f"{name}: {token} has no value")
        if kind not in [str(member.value) for member in TokenSelection]:
            raise SettingsError(f"{name}: {token}: {kind!r} is not a kind of token")
        if kind == TokenSelection.FILE_TOKEN.value and len(text.splitlines()) > 1:
            raise SettingsError(
                f"{name}: {token} is used in file names, so its value is one line"
            )
        about = " ".join(str(row.get("description") or "").split())
        tokens[token] = [text, kind, about]
    return tokens


def _convert_sites(found: Field, value: Any) -> dict[str, dict[str, Any]]:
    """The sites as the file holds them. A credential that is not sent stays
    as it is; a site without an id is new."""
    name = found.label
    stored: Mapping[str, Any] = found.stored or {}
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise SettingsError(f"{name}: expected a list of sites")
    sites: dict[str, dict[str, Any]] = {}
    for row in value:
        site_id = str(row.get("id") or "")
        if site_id and (site_id not in stored or site_id in sites):
            raise SettingsError(f"{name}: there is no site {site_id!r} to change")
        before = stored.get(site_id, {})
        site: dict[str, Any] = {
            "label": str(row.get("label", "")).strip(),
            "enabled": bool(row.get("enabled", False)),
            "base_url": str(row.get("base_url", "")).strip(),
        }
        for key in _SITES[found.path]:
            site[key] = str(row[key] if key in row else before.get(key, ""))
        for key in _SITE_SWITCHES.get(found.path, ()):
            site[key] = bool(row.get(key, False))
        shown = site["label"] or site["base_url"] or "the new site"
        if site["base_url"] and not re.match(r"(?i)https?://[^/\s]+", site["base_url"]):
            raise SettingsError(
                f"{name}: {shown}: the address starts with https:// or http://"
            )
        if found.path == _LIBRARIES and site["app"] not in LIBRARIES:
            raise SettingsError(
                f"{name}: {shown}: the app is one of " + ", ".join(LIBRARIES)
            )
        if site["enabled"]:
            missing = [
                text
                for key, text in (
                    ("label", "name"),
                    ("base_url", "address"),
                    *((key, _SITE_LABELS[key]) for key in _SITES[found.path]),
                )
                if not site[key]
            ]
            if missing:
                raise SettingsError(
                    f"{name}: {shown} needs its {', '.join(missing)}, or turning off"
                )
        sites[site_id or uuid4().hex[:12]] = site
    return sites


def _convert(found: Field, value: Any) -> Any:
    """`value` as the form sent it, as the profile holds it; or why not."""
    name = found.label
    if found.kind == "bool":
        if not isinstance(value, bool):
            raise SettingsError(f"{name}: expected true or false")
        return value
    if found.kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise SettingsError(f"{name}: expected a whole number")
        return value
    if found.kind == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SettingsError(f"{name}: expected a number")
        return float(value)
    if found.kind in ("text", "secret"):
        if not isinstance(value, str):
            raise SettingsError(f"{name}: expected text")
        return value
    if found.kind == "choice":
        allowed = [c["value"] for c in found.choices or ()]
        if value not in allowed:
            raise SettingsError(
                f"{name}: {value!r} is not one of " + ", ".join(allowed)
            )
        return value
    if found.kind == "order":
        if not isinstance(value, list) or sorted(map(str, value)) != sorted(
            found.value
        ):
            raise SettingsError(f"{name}: expected every tracker once")
        return value
    if found.kind == "words":
        if not isinstance(value, list) or not all(
            isinstance(word, str) and word.strip() and "," not in word for word in value
        ):
            raise SettingsError(f"{name}: expected a list of names")
        return list(dict.fromkeys(word.strip() for word in value))
    if found.kind == "color":
        if not isinstance(value, str) or not _COLOR.fullmatch(value):
            raise SettingsError(f"{name}: expected a color such as #f5c70a")
        return value
    if found.kind == "rules":
        return _convert_rules(name, value)
    if found.kind == "tokens":
        return _convert_user_tokens(name, value)
    if found.kind == "sites":
        return _convert_sites(found, value)
    # json
    if not isinstance(value, str):
        raise SettingsError(f"{name}: expected JSON text")
    try:
        parsed = json.loads(value) if value.strip() else None
    except json.JSONDecodeError as error:
        raise SettingsError(
            f"{name}: not valid JSON ({error.msg}, line {error.lineno})"
        ) from None
    if not isinstance(parsed, (dict, list)):
        raise SettingsError(f"{name}: expected a JSON object or array")
    return parsed


def _place(
    document: MutableMapping[str, Any],
    defaults: Mapping[str, Any],
    path: str,
    value: Any,
) -> None:
    """Put `value` at `path`, making the tables on the way in the default's
    shape (a table, or an inline table like ``specific_params``)."""
    *tables, key = path.split(".")
    table: MutableMapping[str, Any] = document
    default: Any = defaults
    for name in tables:
        default = default.get(name) if isinstance(default, Mapping) else None
        current = table.get(name)
        if not isinstance(current, MutableMapping):
            table[name] = (
                tomlkit.inline_table()
                if isinstance(default, InlineTable)
                else tomlkit.table()
            )
        table = table[name]
    default = default.get(key) if isinstance(default, Mapping) else None
    existing = table.get(key)
    if isinstance(value, dict):
        item = (
            tomlkit.inline_table()
            if isinstance(existing, InlineTable)
            else tomlkit.table()
        )
        item.update(value)
        table[key] = item
    else:
        table[key] = value


def _place_change(
    document: MutableMapping[str, Any],
    defaults: Mapping[str, Any],
    found: Field,
    value: Any,
) -> None:
    """Put a field's new value in the profile, with what follows from it."""
    _place(document, defaults, found.path, value)
    if found.kind == "rules":
        # rules nobody changed follow the ones NfoForge comes with
        _place(document, defaults, _TITLE_RULES_MODIFIED, value != found.default)
    elif found.kind == "sites":
        # no tracker is left pointing at a site that is gone
        gone = set(found.stored or {}) - set(value)
        hosts = (
            document.get("tracker", {}).get("settings", {}).get("last_used_img_host")
        )
        if gone and isinstance(hosts, Mapping):
            kept = {
                tracker: host
                for tracker, host in _plain(hosts).items()
                if str(host).rpartition(":")[2] not in gone
            }
            _place(document, defaults, _LAST_IMAGE_HOSTS, kept)


def _apply(
    form: SettingsForm,
    document: MutableMapping[str, Any],
    defaults: Mapping[str, Any],
    changes: Mapping[str, Any],
) -> list[str]:
    """Put `changes` in `document`; the paths whose value really changed."""
    fields = form.fields()
    unknown = sorted(set(changes) - set(fields))
    if unknown:
        raise SettingsError("Unknown settings: " + ", ".join(unknown))
    changed = []
    for dotted, value in changes.items():
        found = fields[dotted]
        converted = _convert(found, value)
        if found.kind != "secret" and converted == _sent_value(found):
            continue
        _place_change(document, defaults, found, converted)
        changed.append(dotted)
    return changed


def draft_settings(profile: str, path: Path, changes: Mapping[str, Any]) -> AppConfig:
    """The settings the profile would have with `changes` saved, for showing
    what they do. Nothing is written. Raises `SettingsError` as a save would."""
    validator = ConfigManager.validator()
    _data, document = _read(path)
    if changes:
        form = read_form(profile, path, validator)
        _apply(form, document, _defaults(validator), changes)
    try:
        validator.validate_profile_document(
            tomlkit.parse(TomlConfigCodec.dumps(document)), dry_run=False
        )
    except Exception as error:
        raise SettingsError(str(error) or type(error).__name__) from error
    return validator.settings


@dataclass(slots=True)
class SaveOutcome:
    form: SettingsForm
    backup: Path | None
    changed: list[str]


def save_changes(
    profile: str,
    path: Path,
    version: str,
    changes: Mapping[str, Any],
    validator: ConfigManager | None = None,
) -> SaveOutcome:
    """Write `changes` (dotted path -> value, as the form holds it) to the
    profile at `path`.

    Raises:
        SettingsConflict: the file is not the one `version` names.
        SettingsError: a path no form field has, a value of the wrong kind,
            or a profile that would not load afterwards (with the reason).
    """
    validator = validator or ConfigManager.validator()
    form = read_form(profile, path, validator)
    if form.version != version:
        raise SettingsConflict(
            "The profile changed on disk since this page read it (config "
            "edit may have saved it). Reload to see it, then "
            "make your changes again."
        )
    data, document = _read(path)
    changed = _apply(form, document, _defaults(validator), changes)
    if not changed:
        return SaveOutcome(form=form, backup=None, changed=[])

    backup = _write(path, data, document, validator)
    return SaveOutcome(
        form=read_form(profile, path, validator), backup=backup, changed=changed
    )


def _write(
    path: Path,
    data: bytes,
    document: MutableMapping[str, Any],
    validator: ConfigManager,
) -> Path:
    """Save `document` over the profile that held `data`, if it would load.
    Returns the copy kept of the old one."""
    text = TomlConfigCodec.dumps(document)
    if (problem := _load_problem(validator, tomlkit.parse(text))) is not None:
        raise SettingsError(f"Not saved: the profile would not load: {problem}")

    backup = ConfigManager.backup_path(path)
    try:
        backup.write_bytes(data)
        atomic_write_text(path, text)
    except OSError as error:
        raise SettingsError(f"Could not save {path}: {error}") from error
    return backup


def save_preset(
    path: Path,
    name: str,
    values: Mapping[str, Any] | None,
    *,
    was: str | None = None,
    replace: bool = False,
    validator: ConfigManager | None = None,
) -> None:
    """Keep a preset (`config.presets.RunPreset`) in the profile at `path`, or
    with None for its values delete it.

    `was` is the name it had, when it is one that is there already. A new or
    renamed one takes another's place only with `replace`. What is None or
    empty in `values` is left out, for the profile to say.
    """
    name = " ".join(name.split())
    if not name:
        raise SettingsError("Give the preset a name")
    data, document = _read(path)
    presets = document.get("presets")
    if not isinstance(presets, MutableMapping):
        if values is None:
            return
        presets = document["presets"] = tomlkit.table(is_super_table=True)
    if values is None:
        if name not in presets:
            return
        del presets[name]
        if not presets:
            del document["presets"]
    else:
        given = {key: value for key, value in values.items() if value not in _UNSET}
        try:
            parse_presets({name: given})
        except ConfigError as error:
            raise SettingsError(str(error)) from None
        if name != was and name in presets and not replace:
            raise SettingsError(f"There is a preset named {name} already")
        if was is not None and was != name and was in presets:
            del presets[was]
        table = tomlkit.table()
        for key, value in given.items():
            if isinstance(value, Mapping):
                inline = tomlkit.inline_table()
                inline.update(value)
                value = inline
            table[key] = value
        presets[name] = table
    _write(path, data, document, validator or ConfigManager.validator())


_UNSET = (None, "", [], (), {})


def remember_image_hosts(
    path: Path,
    hosts: Mapping[TrackerSelection, ImageHostRef],
    validator: ConfigManager | None = None,
) -> bool:
    """Keep the image host each tracker used last in the profile at `path`, for
    its next release. Returns whether that changed anything."""
    data, document = _read(path)
    settings = document.get("tracker", {}).get("settings", {})
    before = _plain(settings.get("last_used_img_host") or {})
    after = before | {str(tracker): host.key() for tracker, host in hosts.items()}
    if after == before:
        return False
    validator = validator or ConfigManager.validator()
    _place(document, _defaults(validator), _LAST_IMAGE_HOSTS, after)
    _write(path, data, document, validator)
    return True


def remember_trackers(
    path: Path,
    picked: Collection[TrackerSelection],
    validator: ConfigManager | None = None,
) -> bool:
    """Have the profile at `path` tick `picked`, and no others, for new uploads.
    Returns whether that changed anything."""
    data, document = _read(path)
    validator = validator or ConfigManager.validator()
    defaults = _defaults(validator)
    tables = document.get("tracker", {})
    changed = False
    for table, tracker in TRACKER_TABLES.items():
        ticked = tracker in picked
        if bool(tables.get(table, {}).get("enabled", False)) != ticked:
            _place(document, defaults, f"tracker.{table}.enabled", ticked)
            changed = True
    if changed:
        _write(path, data, document, validator)
    return changed


def read_appearance(path: Path) -> dict[str, Any] | None:
    """How the web UI looks with the profile at `path`, or None when nobody has
    chosen that in it. The page knows the choices, and shows its own for one it
    does not."""
    look = _read(path)[1].get("appearance")
    return _plain(look) if isinstance(look, Mapping) else None


def save_appearance(path: Path, look: Mapping[str, Any]) -> None:
    """Keep how the web UI looks in the profile at `path`.

    Nothing else in the file changes and nothing loads by it, so there is no
    check, and no copy kept of the file as it was before each pick.
    """
    _, document = _read(path)
    table = tomlkit.table()
    table.update({key: value for key, value in look.items() if value is not None})
    document["appearance"] = table
    try:
        atomic_write_text(path, tomlkit.dumps(document))
    except OSError as error:
        raise SettingsError(f"Could not save {path}: {error}") from error


def save_release_note(
    path: Path, name: str, text: str | None, validator: ConfigManager | None = None
) -> None:
    """Keep a release note in the profile under `name`, in place of any there,
    or with None delete it."""
    name = name.strip()
    if not name:
        raise SettingsError("Give the note a name")
    data, document = _read(path)
    section = document.get("release_notes")
    notes = section.get("notes") if isinstance(section, MutableMapping) else None
    if not isinstance(notes, MutableMapping):
        raise SettingsError(f"{path.name} has no place for saved release notes")
    if text is None:
        if name not in notes:
            return
        del notes[name]
    elif notes.get(name) == text:
        return
    else:
        notes[name] = text
    _write(path, data, document, validator or ConfigManager.validator())


def _sent_value(found: Field) -> Any:
    """The field's value as `_convert` would return it, to skip a no-op."""
    if found.kind == "json":
        try:
            return json.loads(found.value)
        except (TypeError, json.JSONDecodeError):
            return None
    if found.kind == "tokens":
        return {
            row["name"]: [row["value"], row["type"], row["description"]]
            for row in found.value
        }
    if found.kind == "sites":
        return found.stored
    if (
        found.kind == "float"
        and isinstance(found.value, int)
        and not isinstance(found.value, bool)
    ):
        return float(found.value)
    return found.value
