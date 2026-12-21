"""Settings that hold one of a fixed set of choices, and how a profile spells
them.

The code that reads and writes a profile (`nfoforge.config.operations`) and the
packaged default both hold these as their enum's number: ``crop_mode = 2``. A
number means nothing to someone editing the file, so a profile on disk spells
each one by name instead, with the choices beside it::

    crop_mode = "AUTO" # one of: DISABLED, AUTO, MANUAL

`spell_choices` turns numbers into names as a profile is written;
`read_choices` turns names back into numbers as it is loaded, so nothing past
the load sees the difference. A name is matched without regard to case, and
the label the desktop app shows ("Automatic") is taken too; so is the old
number, so a profile written before schema 14 loads unchanged.

The template flags below were stored as ``0``/``1`` for the same reason the
choices were numbers; a profile spells them ``true``/``false``.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, MutableMapping, Sequence
from enum import Enum
from typing import Any

import tomlkit

from nfoforge.enums.cropping import Cropping
from nfoforge.enums.logging_settings import LogLevel
from nfoforge.enums.multi_episode_style import MultiEpisodeStyle
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.enums.subtitles import SubtitleAlignment
from nfoforge.enums.theme import NfoForgeTheme
from nfoforge.enums.token_replacer import ColonReplace
from nfoforge.enums.trackers.beyondhd import BHDLiveRelease, BHDPromo
from nfoforge.enums.url_type import URLType
from nfoforge.exceptions import ConfigError

# a file name's colon has three choices; the other two only suit a title, and
# the 8 -> 9 migration moved them to REPLACE_WITH_DASH
_FILENAME_COLON = (
    ColonReplace.KEEP,
    ColonReplace.DELETE,
    ColonReplace.REPLACE_WITH_DASH,
)

# each setting's choices; a `*` matches any one table name, e.g. every tracker
CHOICE_SETTINGS: Mapping[str, Sequence[Enum]] = {
    "general.nfo_forge_theme": tuple(NfoForgeTheme),
    "general.log_level": tuple(LogLevel),
    "tracker.*.url_type": tuple(URLType),
    "tracker.beyond_hd.promo": tuple(BHDPromo),
    "tracker.beyond_hd.live_release": tuple(BHDLiveRelease),
    "movie_management.mvr_colon_replace_filename": _FILENAME_COLON,
    "movie_management.mvr_colon_replace_title": tuple(ColonReplace),
    "series_management.tvr_colon_replace_filename": _FILENAME_COLON,
    "series_management.tvr_colon_replace_title": tuple(ColonReplace),
    "series_management.tvr_multi_episode_style": tuple(MultiEpisodeStyle),
    "screenshots.crop_mode": tuple(Cropping),
    "screenshots.ss_mode": tuple(ScreenShotMode),
    "screenshots.subtitle_alignment": tuple(SubtitleAlignment),
    "urls.type": tuple(URLType),
}

FLAG_SETTINGS: frozenset[str] = frozenset(
    {
        "template_settings.trim_blocks",
        "template_settings.lstrip_blocks",
        "template_settings.keep_trailing_newline",
    }
)


def _matches(path: tuple[str, ...], pattern: str) -> bool:
    parts = pattern.split(".")
    return len(parts) == len(path) and all(
        part in ("*", name) for part, name in zip(parts, path, strict=True)
    )


def choice_for(path: str) -> Sequence[Enum] | None:
    """The choices a setting's value is one of, by its dotted path."""
    parts = tuple(path.split("."))
    for pattern, choices in CHOICE_SETTINGS.items():
        if _matches(parts, pattern):
            return choices
    return None


def choice_names(choices: Sequence[Enum]) -> list[str]:
    """The names a setting of `choices` is written with, in order."""
    return [member.name for member in choices]


def _plain(value: Any) -> Any:
    return value.unwrap() if hasattr(value, "unwrap") else value


def _normal(text: str) -> str:
    return text.strip().casefold().replace(" ", "_").replace("-", "_")


def find_choice(choices: Sequence[Enum], value: Any) -> Enum | None:
    """The member `value` names: its name, its label or its number."""
    value = _plain(value)
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return next((m for m in choices if m.value == value), None)
    if isinstance(value, str):
        wanted = _normal(value)
        return next(
            (m for m in choices if wanted in {_normal(m.name), _normal(str(m))}),
            None,
        )
    return None


def _leaves(
    document: MutableMapping[str, Any], prefix: tuple[str, ...] = ()
) -> Iterator[tuple[MutableMapping[str, Any], str, str]]:
    """Every value in `document`: its table, its key and its dotted path."""
    for key, value in list(document.items()):
        path = (*prefix, str(key))
        if isinstance(value, MutableMapping):
            yield from _leaves(value, path)
        else:
            yield document, str(key), ".".join(path)


def read_choices(document: MutableMapping[str, Any]) -> None:
    """Turn each choice in `document` into its number, and each flag into 0/1,
    in place. Called on a profile as it is loaded.

    Raises:
        ConfigError: naming the setting and its choices, when a value names
            none of them.
    """
    for table, key, path in _leaves(document):
        if path in FLAG_SETTINGS:
            value = _plain(table[key])
            if isinstance(value, bool):
                table[key] = int(value)
            continue
        choices = choice_for(path)
        if choices is None:
            continue
        member = find_choice(choices, table[key])
        if member is None:
            raise ConfigError(
                f"Invalid value at {path}: {_plain(table[key])!r} is not one of "
                + ", ".join(choice_names(choices))
            )
        table[key] = member.value


def spell_choices(document: MutableMapping[str, Any]) -> None:
    """Spell each choice in `document` by name, with its choices in a comment,
    and each flag as true/false, in place. Called on a profile as it is
    written. A value that names no choice is left as it is.
    """
    for table, key, path in _leaves(document):
        if path in FLAG_SETTINGS:
            value = _plain(table[key])
            if type(value) is int and value in (0, 1):
                table[key] = bool(value)
            continue
        choices = choice_for(path)
        if choices is None:
            continue
        member = find_choice(choices, table[key])
        if member is None:
            continue
        item = tomlkit.string(member.name)
        item.comment("one of: " + ", ".join(choice_names(choices)))
        table[key] = item
