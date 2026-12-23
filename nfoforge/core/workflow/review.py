"""The review before an upload: what each tracker is about to be sent.

It is one question (`overview`), raised once everything is worked out and
before anything leaves the machine: each tracker's title, NFO, screenshots and
possible duplicates. The answer says which trackers to go ahead with, and
gives the text of any NFO the person changed.

The possible duplicates are part of it rather than a question each, so a
tracker that may already have the release, or could not be asked, is shown
with its reason and starts left out.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from nfoforge.core.workflow.decisions import Decision, DecisionKind
from nfoforge.core.workflow.upload import DupeCheckResult
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.packages.custom_types import (
    DISABLED_HOST,
    ImageHostRef,
    ImageUploadData,
    ImageUploadFromTo,
)
from nfotokens.rename_files import RenamePlan


def dupes_shown(tracker: TrackerSelection, dupes: DupeCheckResult) -> dict[str, Any]:
    """What there is against uploading to `tracker`: a group it does not take,
    what its duplicate check found, or why that could not be made."""
    name, problem = str(tracker), ""
    if name in dupes.unverified:
        reason = dupes.errors.get(name, "unknown error")
        problem = f"Could not be checked for duplicates: {reason}"
    elif name in dupes.found:
        problem = "May already have this release"
    if banned := dupes.banned.get(name):
        problem = f"{banned}. {problem}" if problem else banned
    return {
        "problem": problem,
        "dupes": [
            {
                "name": str(getattr(item, "name", None) or item),
                "url": str(getattr(item, "url", None) or ""),
            }
            for item in dupes.matches.get(name, [])
        ],
    }


def overview_decision(
    release_data: Mapping[TrackerSelection, Mapping[str, str | None]],
    *,
    dupes: DupeCheckResult,
    images: Mapping[TrackerSelection, Mapping[int, ImageUploadData]],
    hosts: Mapping[TrackerSelection, ImageUploadFromTo],
    screenshots: Sequence[Path],
    comparison: bool = False,
    rename_plan: RenamePlan | None = None,
) -> Decision:
    """The review of `release_data`, each tracker's title and NFO.

    `rename_plan` is the rename the answer sets off, shown with it.
    """
    trackers: list[dict[str, Any]] = []
    for tracker, data in release_data.items():
        shown = dupes_shown(tracker, dupes)
        host = hosts[tracker].img_to if tracker in hosts else None
        count = len(images.get(tracker) or ())
        trackers.append(
            {
                "name": tracker.name,
                "code": tracker.short_name,
                "label": str(tracker),
                "title": data.get("title") or "",
                "nfo": data.get("nfo") or "",
                **shown,
                "selected": not shown["problem"],
                "screenshots": count,
                "image_host": str(host)
                if count and isinstance(host, ImageHostRef) and host != DISABLED_HOST
                else "",
            }
        )
    return Decision(
        DecisionKind.OVERVIEW,
        "Review the upload. Nothing has been sent yet.",
        hint="pass --no-review to upload without it",
        context={
            "trackers": trackers,
            "screenshots": [str(path) for path in screenshots],
            "comparison": comparison,
            "renames": renames_shown(rename_plan),
        },
    )


def renames_shown(plan: RenamePlan | None) -> list[dict[str, str]]:
    """Each folder and file that gets another name, by name alone."""
    if plan is None:
        return []
    moves = [*plan.directory_targets.items(), *plan.file_targets.items()]
    return [
        {"from": old.name, "to": new.name} for old, new in moves if old.name != new.name
    ]


def review_text(decision: Decision) -> str:
    """The review as plain text, for a terminal."""
    parts: list[str] = []
    renames = decision.context.get("renames") or ()
    if renames:
        lines = ["Renamed when you upload:"]
        lines += [f"    {item['from']} -> {item['to']}" for item in renames]
        parts.append("\n".join(lines))
    for item in decision.context.get("trackers") or ():
        lines = [f"=== {item['label']} ({item['code']}) ==="]
        if item["title"]:
            lines.append(f"Title: {item['title']}")
        shots = f"Screenshots: {item['screenshots'] or 'none'}"
        if item["image_host"]:
            shots += f", to {item['image_host']}"
        lines.append(shots)
        if item["problem"]:
            lines.append(f"! {item['problem']}")
        lines += [
            f"    {dupe['name']}" + (f"  {dupe['url']}" if dupe["url"] else "")
            for dupe in item["dupes"]
        ]
        lines += ["NFO:", item["nfo"] or "(empty)"]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)
