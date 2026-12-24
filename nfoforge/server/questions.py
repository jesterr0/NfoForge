"""A run's question as the page renders it.

The page draws one form per `DecisionShape`, as the terminal prompter and the
full-screen interface do, so everything a form needs is worked out here, where
`answers` already knows it: the fields of a `FIELDS` question, the rows of a
`MAPPING`, the limits of a `MULTI`, the candidates of an `IMAGES` pick. The
answer goes back through `check_answer` on the server, so the page never has
the last word on what fits.

Image files are never named to the page by their path: each is a link the
server answers only while that question is open (`files_of`).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from nfoforge.core.workflow.answers import (
    fields_of,
    label_of,
    path_rules,
    rows_of,
    text_rules,
)
from nfoforge.core.workflow.decisions import Decision, DecisionKind, DecisionShape
from nfoforge.core.workflow.pairs import clean_move, shown_pairs

_LISTED = 500
"""At most this many items of a question's listing go to the page."""


def _listing(decision: Decision) -> list[str]:
    """What a yes/no question is about: the files a rename moves, the dupes."""
    shown: list[str] = []
    for key in ("matches", "files"):
        items = decision.context.get(key)
        if isinstance(items, dict):
            shown += [f"{src} -> {dst}" for src, dst in items.items()]
        elif isinstance(items, list):
            shown += [str(item) for item in items]
    return shown[:_LISTED]


def question_payload(
    decision: Decision, file_url: Callable[[str], str] | None = None
) -> dict[str, Any]:
    """`decision` for the page. `file_url` links a file of the question's for
    the page to show; without it images are left out."""
    shape = decision.answer_shape
    context = decision.context
    about = context.get("about") or {}
    titles = context.get("titles") or {}
    payload: dict[str, Any] = {
        "id": decision.id,
        "kind": str(decision.kind),
        "prompt": decision.prompt,
        "shape": str(shape),
        "hint": decision.hint,
        "options": [
            {
                "value": option,
                "label": label_of(decision, option),
                # its poster, plot and page, when the question has them
                **({"about": about[option]} if option in about else {}),
                # shown over it, such as the full path of a file it names
                **({"title": str(titles[option])} if option in titles else {}),
            }
            for option in decision.options
        ],
        "default": decision.default,
    }
    if shape is DecisionShape.CONFIRM:
        payload["listing"] = _listing(decision)
        payload["pairs"] = shown_pairs(context.get("pairs"))
        payload["move"] = clean_move(context.get("move"))
    elif shape is DecisionShape.MULTI:
        payload["minimum"] = int(context.get("minimum") or 0)
        payload["maximum"] = int(context.get("maximum") or 0)
    elif shape is DecisionShape.TEXT:
        numeric, optional = text_rules(decision)
        payload["numeric"] = numeric
        payload["optional"] = optional
        payload["path"], payload["start"] = path_rules(decision)
    elif shape is DecisionShape.FIELDS:
        tokens = decision.kind is DecisionKind.PROMPT_TOKENS
        payload["fields"] = [
            {
                **item.to_dict(),
                "title": item.title,
                # a template's token may be left empty
                "required": item.required and not tokens,
            }
            for item in fields_of(decision)
        ]
        payload["default"] = None  # a field's default is on the field
    elif shape is DecisionShape.MAPPING:
        labels = context.get("row_labels") or {}
        payload["rows"] = [
            {"value": row, "label": str(labels.get(row, row))}
            for row in rows_of(decision)
        ]
        payload["optional"] = bool(context.get("optional"))
        payload["episodes"] = (
            decision.kind is DecisionKind.EPISODE_MAPPING and not decision.options
        )
    elif shape is DecisionShape.IMAGES:
        payload["candidates"] = int(context.get("candidates") or 0)
        payload["automatic"] = [int(n) for n in context.get("automatic") or ()]
        payload["comparison"] = bool(context.get("comparison"))
        payload["minimum"] = int(context.get("minimum") or 0)
        payload["maximum"] = int(context.get("maximum") or 0)
        payload["images"] = (
            [
                [
                    {"url": file_url(str(image)), "name": Path(image).name}
                    for image in group
                ]
                for group in context.get("images") or ()
            ]
            if file_url
            else []
        )
    elif shape is DecisionShape.REVIEW:
        payload["trackers"] = [dict(item) for item in context.get("trackers") or ()]
        payload["comparison"] = bool(context.get("comparison"))
        payload["renames"] = [dict(item) for item in context.get("renames") or ()]
        payload["screenshots"] = (
            [
                {"url": file_url(str(image)), "name": Path(image).name}
                for image in context.get("screenshots") or ()
            ]
            if file_url
            else []
        )
    if file_url and (page := _review_page(decision)):
        payload["review_page"] = file_url(str(page))
    return payload


def _review_page(decision: Decision) -> Path | None:
    """The screenshot review page a question points at, when there is one."""
    for key in ("review_page", "images"):
        value = decision.context.get(key)
        if isinstance(value, str) and value.endswith(".html"):
            return Path(value)
    return None


def files_of(decision: Decision | None) -> Path | None:
    """The folder whose files the page may fetch while `decision` is open: the
    review page's (the screenshots are under it), the folder of images a
    sync question points at, or that of an upload review's screenshots."""
    if decision is None:
        return None
    if decision.answer_shape is DecisionShape.REVIEW:
        shots = [Path(image) for image in decision.context.get("screenshots") or ()]
        folders = {image.parent.resolve() for image in shots}
        return folders.pop() if len(folders) == 1 else None
    page = _review_page(decision)
    if page is not None:
        return page.parent.resolve()
    images = decision.context.get("images")
    if isinstance(images, str) and images:
        return Path(images).resolve()
    return None


def file_link(root: Path | None, base: str) -> Callable[[str], str] | None:
    """Links to files under `root`, below the URL `base`; None without a root.

    A file outside `root` gets an empty link: the server would refuse it.
    """
    if root is None:
        return None

    def link(path: str) -> str:
        try:
            relative = Path(path).resolve().relative_to(root)
        except ValueError:
            return ""
        return f"{base}/{quote(relative.as_posix())}"

    return link
