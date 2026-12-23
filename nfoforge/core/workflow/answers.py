"""Holding an answer to the shape of its question.

`check_answer` is the one place an answer is checked, whoever gave it: a
`--answer` on the command line, a terminal prompt, a saved job's `jobs answer`,
or a plugin's own interface. It returns the answer in its plain form (a bool, a
string, a dict of strings) or raises `AnswerError` saying what is wrong, so
every way of answering accepts and rejects the same things.

What each shape reads from a decision:

- `CONFIRM`: nothing. Takes a bool, or yes/no/y/n/true/false. An interface
  lists `context["files"]` above it; the web UI draws `context["pairs"]`
  instead when there are any, each encode beside its source.
- `CHOICE`: `options`. Labels for them, if any, in `context["labels"]`.
- `MULTI`: `options`, and `context["minimum"]` / `["maximum"]` if set. Takes a
  list, or a comma-separated string.
- `TEXT`: `context["numeric"]` (a whole number) and `context["optional"]`
  (nothing is an answer too, returned as None). Quotes around the whole
  answer are dropped, as a pasted path has them. `context["path"]` says it is
  the path of a `file`, a `folder` or `any`, and `context["start"]` where to
  look for it.
- `FIELDS`: `context["fields"]`, a list of `Field.to_dict()`. Takes a dict of
  field name to value.
- `MAPPING`: `context["rows"]` and `options`, `context["optional"]` (a row may
  map to nothing, None) and `context["row_labels"]`. Takes a dict of row to
  option.
- `IMAGES`: `context["candidates"]`, and `minimum`, `maximum`, `comparison` as
  the review page sets them; `images`, each candidate's files, and `automatic`,
  the numbers taken by `auto`, for an interface that shows them. Takes
  numbers, 1-based, or `auto`.
- `REVIEW`: `context["trackers"]`, what each tracker is to be sent. Takes yes
  (every tracker without a problem), the trackers to upload to, or a dict of
  `trackers` and `nfos`, the text of each NFO that was changed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Any

from nfoforge.core.screenshots.review import AUTO, parse_picks, pick_problem
from nfoforge.core.workflow.decisions import Decision, DecisionKind, DecisionShape

_YES = {"y", "yes", "true"}
_NO = {"n", "no", "false"}
_EPISODE = re.compile(r"^\s*s?(\d+)\s*(?:e|x|\s)\s*(\d+)\s*$", re.IGNORECASE)


class AnswerError(ValueError):
    """An answer that does not fit its question."""


class FieldKind(StrEnum):
    TEXT = "text"
    SECRET = "secret"  # noqa: S105 - a field kind, not a password
    """Never echoed, logged or printed back."""
    PATH = "path"
    """A file or folder; not checked for existence here."""


@dataclass(frozen=True, slots=True)
class Field:
    """One value a `FIELDS` question asks for."""

    name: str
    label: str = ""
    kind: FieldKind = FieldKind.TEXT
    required: bool = True
    default: str | None = None

    @property
    def title(self) -> str:
        return self.label or self.name

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "kind": str(self.kind),
            "required": self.required,
            "default": self.default,
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> Field:
        default = document.get("default")
        return cls(
            name=str(document["name"]),
            label=str(document.get("label") or ""),
            kind=FieldKind(document.get("kind") or FieldKind.TEXT),
            required=bool(document.get("required", True)),
            default=None if default is None else str(default),
        )


def fields_of(decision: Decision) -> list[Field]:
    """The fields a `FIELDS` question asks for."""
    if decision.kind is DecisionKind.PROMPT_TOKENS and "fields" not in decision.context:
        # a template may leave a prompt token empty
        return [
            Field(str(name), required=False)
            for name in decision.context.get("tokens") or ()
        ]
    return [Field.from_dict(item) for item in decision.context.get("fields") or ()]


def rows_of(decision: Decision) -> list[str]:
    """The rows a `MAPPING` question asks about."""
    if decision.kind is DecisionKind.EPISODE_MAPPING and "rows" not in decision.context:
        return [str(name) for name in decision.context.get("files") or ()]
    return [str(row) for row in decision.context.get("rows") or ()]


def label_of(decision: Decision, option: str) -> str:
    """How an option is shown to a person."""
    labels = decision.context.get("labels")
    if isinstance(labels, Mapping) and option in labels:
        return str(labels[option])
    # the built-in choices keep each option's description under its own key
    legacy = decision.context.get(option)
    return str(legacy) if isinstance(legacy, str) else option


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _YES:
        return True
    if text in _NO:
        return False
    raise AnswerError("Answer yes or no")


def _as_option(decision: Decision, value: Any) -> str:
    if value is None or isinstance(value, bool | list | dict):
        raise AnswerError("Answer with one of the choices")
    text = str(value).strip()
    if decision.options and text not in decision.options:
        raise AnswerError(
            f"{text!r} is not one of the choices: {', '.join(decision.options)}"
        )
    return text


def _items(value: Any) -> list[Any]:
    if isinstance(value, list | tuple):
        return list(value)
    if isinstance(value, str):
        return [part for part in re.split(r"[,\s]+", value.strip()) if part]
    raise AnswerError("Answer with a list of choices")


def _as_options(decision: Decision, value: Any) -> list[str]:
    chosen = [_as_option(decision, item) for item in _items(value)]
    chosen = list(dict.fromkeys(chosen))
    minimum = int(decision.context.get("minimum") or 0)
    maximum = int(decision.context.get("maximum") or 0)
    if minimum and len(chosen) < minimum:
        raise AnswerError(f"Choose at least {minimum}")
    if maximum and len(chosen) > maximum:
        raise AnswerError(f"Choose at most {maximum}")
    return chosen


def text_rules(decision: Decision) -> tuple[bool, bool]:
    """Whether a `TEXT` answer must be a number, and whether it may be empty."""
    if decision.kind is DecisionKind.MAL_ID:
        return True, True
    context = decision.context
    return bool(context.get("numeric")), bool(context.get("optional"))


def path_rules(decision: Decision) -> tuple[str, str]:
    """What a `TEXT` answer that is a path names (`file`, `folder` or `any`; ""
    when it is no path), and the folder to look for it in, if known."""
    pick = decision.context.get("path")
    if pick not in ("file", "folder", "any"):
        return "", ""
    return pick, str(decision.context.get("start") or "")


def _unquoted(text: str) -> str:
    """`text` without one pair of quotes around all of it.

    A path copied from a file manager ("Copy as path" on Windows) or a shell
    comes quoted, and the quotes are never part of the name.
    """
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1].strip()
    return text


def _as_text(decision: Decision, value: Any) -> str | int | None:
    numeric, optional = text_rules(decision)
    if isinstance(value, str):
        value = _unquoted(value.strip())
    empty = value is None or value is False or not str(value).strip()
    if empty:
        if optional:
            return None
        raise AnswerError("An answer is needed")
    if isinstance(value, bool | list | dict):
        raise AnswerError("Answer with a single value")
    text = str(value).strip()
    if numeric:
        if not text.isdecimal():
            raise AnswerError(f"Not a whole number: {text!r}")
        return int(text)
    return text


def _as_fields(decision: Decision, value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise AnswerError("Answer with a value for each field, as NAME=VALUE pairs")
    fields = {item.name: item for item in fields_of(decision)}
    unknown = sorted(str(name) for name in value if str(name) not in fields)
    if unknown:
        raise AnswerError(
            f"No such field: {', '.join(unknown)} (fields: {', '.join(fields)})"
        )
    answer: dict[str, str] = {}
    for name, item in fields.items():
        given = value.get(name)
        if given is None or isinstance(given, bool | list | dict):
            if given is not None:
                raise AnswerError(f"{item.title} takes text")
            if item.default is not None:
                answer[name] = item.default
            elif item.required:
                raise AnswerError(f"{item.title} is needed")
            continue
        text = str(given)
        if item.kind is FieldKind.PATH:
            text = _unquoted(text.strip())
        if item.required and not text.strip():
            raise AnswerError(f"{item.title} is needed")
        answer[name] = text
    return answer


def _as_episode(row: str, value: Any) -> dict[str, int]:
    if isinstance(value, Mapping):
        try:
            return {"season": int(value["season"]), "episode": int(value["episode"])}
        except (KeyError, TypeError, ValueError):
            pass
    elif isinstance(value, str) and (match := _EPISODE.match(value)):
        return {"season": int(match.group(1)), "episode": int(match.group(2))}
    raise AnswerError(f"{row}: give a season and episode, e.g. S01E02")


def _as_mapping(decision: Decision, value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise AnswerError("Answer with a value for each row")
    rows = rows_of(decision)
    unknown = sorted(str(row) for row in value if str(row) not in rows)
    if unknown:
        raise AnswerError(f"Not asked about: {', '.join(unknown)}")
    missing = [row for row in rows if row not in value]
    if missing:
        raise AnswerError(f"No answer for: {', '.join(missing)}")
    if decision.kind is DecisionKind.EPISODE_MAPPING and not decision.options:
        return {row: _as_episode(row, value[row]) for row in rows}
    optional = bool(decision.context.get("optional"))
    answer: dict[str, str | None] = {}
    for row in rows:
        given = value[row]
        if given is None or (isinstance(given, str) and not given.strip()):
            if not optional:
                raise AnswerError(f"{row}: an answer is needed")
            answer[row] = None
            continue
        try:
            answer[row] = _as_option(decision, given)
        except AnswerError as error:
            raise AnswerError(f"{row}: {error}") from None
    return answer


def _as_images(decision: Decision, value: Any) -> str:
    context = decision.context
    try:
        picks = parse_picks(value, int(context.get("candidates") or 0))
    except ValueError as error:
        raise AnswerError(str(error)) from None
    if picks is None:
        return AUTO
    problem = pick_problem(
        len(picks),
        comparison=bool(context.get("comparison")),
        minimum=int(context.get("minimum") or 0),
        maximum=int(context.get("maximum") or 0),
    )
    if problem:
        raise AnswerError(problem)
    return ",".join(str(index + 1) for index in picks)


def _review_tracker(items: list[Mapping[str, Any]], given: object) -> str:
    """The name of the reviewed tracker `given` means, by name or code."""
    wanted = str(given).strip().casefold()
    for item in items:
        if wanted in {str(item[key]).casefold() for key in ("name", "code", "label")}:
            return str(item["name"])
    known = ", ".join(str(item["code"]) for item in items)
    raise AnswerError(f"{given!r} is not one of the trackers reviewed: {known}")


def _as_review(decision: Decision, value: Any) -> dict[str, Any]:
    items: list[Mapping[str, Any]] = list(decision.context.get("trackers") or ())
    chosen: Any = None
    nfos: Any = {}
    if isinstance(value, Mapping):
        unknown = sorted(str(key) for key in value if key not in ("trackers", "nfos"))
        if unknown:
            raise AnswerError(f"A review takes trackers and nfos, not {unknown[0]}")
        chosen, nfos = value.get("trackers"), value.get("nfos") or {}
    elif isinstance(value, bool) or str(value).strip().lower() in _YES | _NO:
        if not _as_bool(value):
            raise AnswerError(
                "Answer yes or the trackers to upload to; to upload nothing, "
                "leave it unanswered"
            )
    else:
        chosen = value
    if chosen is None:
        trackers = [str(item["name"]) for item in items if item["selected"]]
    else:
        trackers = [_review_tracker(items, given) for given in _items(chosen)]
        trackers = list(dict.fromkeys(trackers))
    if not trackers:
        raise AnswerError("Choose at least one tracker to upload to")
    if not isinstance(nfos, Mapping):
        raise AnswerError("Give the changed NFOs as tracker to text")
    shown = {str(item["name"]): str(item["nfo"]) for item in items}
    changed: dict[str, str] = {}
    for given, text in nfos.items():
        name = _review_tracker(items, given)
        if not isinstance(text, str):
            raise AnswerError(f"The NFO for {given} must be text")
        # a browser sends line breaks its own way, which is not a change
        text = text.replace("\r\n", "\n")
        if text != shown[name].replace("\r\n", "\n"):
            changed[name] = text
    return {"trackers": trackers, "nfos": changed}


def check_answer(decision: Decision, value: Any) -> Any:
    """`value` as an answer to `decision`, in its plain form.

    Raises `AnswerError` naming what is wrong with it.
    """
    shape = decision.answer_shape
    if shape is DecisionShape.CONFIRM:
        return _as_bool(value)
    if shape is DecisionShape.CHOICE:
        return _as_option(decision, value)
    if shape is DecisionShape.MULTI:
        return _as_options(decision, value)
    if shape is DecisionShape.FIELDS:
        return _as_fields(decision, value)
    if shape is DecisionShape.MAPPING:
        return _as_mapping(decision, value)
    if shape is DecisionShape.IMAGES:
        return _as_images(decision, value)
    if shape is DecisionShape.REVIEW:
        return _as_review(decision, value)
    return _as_text(decision, value)


def secret_fields(decision: Decision) -> frozenset[str]:
    """The names of a question's secret fields, which are never shown back."""
    if decision.answer_shape is not DecisionShape.FIELDS:
        return frozenset()
    return frozenset(
        item.name for item in fields_of(decision) if item.kind is FieldKind.SECRET
    )
