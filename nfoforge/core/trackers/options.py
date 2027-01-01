"""What an upload can say about itself, for one release: promo, live or draft,
anonymous and so on.

A tracker's settings in the profile hold these beside its credentials and
layout. Here they are told apart, described for a page to show, and put over the
profile's for a single upload. The profile itself never changes.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields, replace
from enum import Enum
from typing import Any

from nfoforge.config.choices import choice_for, find_choice
from nfoforge.config.models import TrackerSettings
from nfoforge.core.settings_text import HELP, LABELS, TRACKER_TABLES, text_for
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.payloads.trackers import TrackerInfo

UPLOAD_OPTIONS = (
    "live_release",
    "promo",
    "anonymous",
    "internal",
    "personal_release",
    "stream_optimized",
    "opt_in_to_mod_queue",
    "mod_queue_opt_in",
    "draft_queue_opt_in",
    "featured",
    "free",
    "double_up",
    "sticky",
)
"""The settings only the upload itself reads, in the order they are shown."""

_TABLES = {tracker: table for table, tracker in TRACKER_TABLES.items()}


def _path(tracker: TrackerSelection, key: str) -> str:
    return f"tracker.{_TABLES.get(tracker, tracker.name.lower())}.{key}"


def _plain(value: Any) -> Any:
    return value.name if isinstance(value, Enum) else value


def upload_options(
    tracker: TrackerSelection, info: TrackerInfo
) -> list[dict[str, Any]]:
    """The options `tracker` has, each with what the profile says."""
    found = []
    for key in UPLOAD_OPTIONS:
        if not hasattr(info, key):
            continue
        path, value = _path(tracker, key), getattr(info, key)
        choices = choice_for(path)
        option: dict[str, Any] = {
            "key": key,
            "label": text_for(LABELS, path) or key.replace("_", " ").capitalize(),
            "kind": "choice"
            if choices
            else "bool"
            if isinstance(value, bool)
            else "integer",
            "value": _plain(value),
        }
        if choices:
            option["choices"] = [{"value": m.name, "label": str(m)} for m in choices]
        if text := text_for(HELP, path):
            option["help"] = text
        found.append(option)
    return found


def _value(tracker: TrackerSelection, info: TrackerInfo, key: str, given: Any) -> Any:
    """`given` as the setting `key` of `info` holds it."""
    if key not in UPLOAD_OPTIONS or not hasattr(info, key):
        raise ValueError(f"{tracker} has no upload option {key!r}")
    if choices := choice_for(_path(tracker, key)):
        member = find_choice(choices, given)
        if member is None:
            known = ", ".join(choice.name for choice in choices)
            raise ValueError(f"{key} on {tracker} is one of {known}, not {given!r}")
        return member
    if isinstance(getattr(info, key), bool):
        if not isinstance(given, bool):
            raise ValueError(f"{key} on {tracker} is on or off, not {given!r}")
        return given
    # a discount
    if isinstance(given, bool) or not isinstance(given, int) or not 0 <= given <= 100:
        raise ValueError(f"{key} on {tracker} is a percentage, not {given!r}")
    return given


def with_options(
    trackers: TrackerSettings, given: Mapping[str, Mapping[str, Any]]
) -> TrackerSettings:
    """A copy of `trackers` with the options `given`, by `TrackerSelection`
    name, in place of the profile's. Raises `ValueError` for one a tracker does
    not have or take."""
    changed: dict[int, TrackerInfo] = {}
    by_selection = trackers.by_selection() if given else {}
    for name, options in given.items():
        if name not in TrackerSelection.__members__:
            raise ValueError(f"Not a tracker: {name!r}")
        tracker = TrackerSelection[name]
        info = by_selection[tracker]
        changed[id(info)] = replace(
            info,
            **{
                key: _value(tracker, info, key, value) for key, value in options.items()
            },
        )
    if not changed:
        return trackers
    return replace(
        trackers,
        **{
            one.name: changed[id(info)]
            for one in fields(trackers)
            if id(info := getattr(trackers, one.name)) in changed
        },
    )
