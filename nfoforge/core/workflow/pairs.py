"""Encodes and the sources they were made from, as an input plugin matched them.

A plugin writes them, as plain values (see the plugin docs), so they are put in
one form here before a job keeps them or a page draws them, and whatever does
not fit is left out.
"""

from __future__ import annotations

from typing import Any

MOST = 500
"""At most this many pairs of a release are kept."""


def clean_pairs(value: Any) -> list[dict[str, Any]]:
    return [_clean(pair) for pair in _dicts(value)[:MOST]]


def shown_pairs(value: Any) -> list[dict[str, Any]]:
    """The pairs for a page. Files are named to it by their place in the list,
    never by their path, except the one it can change (`fix`)."""
    shown = []
    for pair in clean_pairs(value):
        source, encode = pair.pop("source_path"), pair.pop("encode_path")
        shown.append({**pair, "frames": bool(source and encode)})
    return shown


def clean_move(value: Any) -> dict[str, Any] | None:
    """Where the files are about to go, or None when nothing is said of it."""
    if not isinstance(value, dict) or not value.get("folder"):
        return None
    return {
        "folder": str(value["folder"]),
        "files": _whole(value.get("files")) or 0,
        "bytes": _whole(value.get("bytes")) or 0,
        "free": _whole(value.get("free")),
        "copies": value.get("copies") is True,
    }


def _clean(pair: dict[str, Any]) -> dict[str, Any]:
    fix = pair.get("fix")
    return {
        "title": _text(pair, "title"),
        "source": _text(pair, "source"),
        "encode": _text(pair, "encode"),
        "source_path": _text(pair, "source_path"),
        "encode_path": _text(pair, "encode_path"),
        "lengths": _lengths(pair.get("lengths")),
        "facts": [
            {
                "label": _text(fact, "label"),
                "source": _text(fact, "source"),
                "encode": _text(fact, "encode"),
                "match": fact["match"] if isinstance(fact.get("match"), bool) else None,
            }
            for fact in _dicts(pair.get("facts"))
        ],
        "problems": _texts(pair.get("problems")),
        "notes": _texts(pair.get("notes")),
        "checks": [
            {
                "group": _text(check, "group"),
                "name": _text(check, "name"),
                "state": check["state"],
                "message": _text(check, "message"),
            }
            for check in _dicts(pair.get("checks"))
            if check.get("state") in ("pass", "warn", "fail")
        ],
        "fix": {
            "id": _text(fix, "id"),
            "path": _text(fix, "path"),
            "given": fix.get("given") is True,
        }
        if isinstance(fix, dict) and fix.get("id")
        else None,
    }


def _text(document: dict[str, Any], name: str) -> str:
    return str(document.get(name) or "")


def _whole(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _dicts(value: Any) -> list[dict[str, Any]]:
    items = value if isinstance(value, list | tuple) else ()
    return [item for item in items if isinstance(item, dict)]


def _texts(value: Any) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list | tuple) else []


def _lengths(value: Any) -> list[float]:
    """Both lengths in seconds, or none: one alone cannot be compared."""
    items = value if isinstance(value, list | tuple) else ()
    given = [
        float(item)
        for item in items
        if isinstance(item, int | float) and not isinstance(item, bool) and item > 0
    ]
    return given if len(given) == len(items) == 2 else []
