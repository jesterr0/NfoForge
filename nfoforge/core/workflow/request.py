"""What one run was asked to do.

The web UI and the command line both
describe a run as a `ReleaseRequest`. Each field other than `path` is an
answer given in advance to a question the run would otherwise have to ask or
work out, so an empty field means "work it out", never "none".

A request is recorded in the job it starts, as JSON, so a job that stops for
input resumes with the same instructions it began with.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
import re
from typing import Any

from nfoforge.backend.trackers.media_support import FILLS_REQUESTS
from nfoforge.enums.automation import AutomationMode
from nfoforge.enums.tracker_selection import TrackerSelection


@dataclass(frozen=True, slots=True)
class ReleaseRequest:
    path: Path
    """The file or folder being released."""

    trackers: tuple[str, ...] = ()
    """Trackers to upload to. Never inferred from the profile when empty."""

    mode: AutomationMode = AutomationMode.INTERACTIVE

    tmdb_id: str | None = None
    imdb_id: str | None = None
    tvdb_id: str | None = None
    """Identify the release directly instead of searching by title. An IMDb ID
    alone is looked up on TMDB; with a TMDB ID it is only what is sent."""

    mal_id: str | None = None
    """Its MyAnimeList ID, or that page's address, over what AniList says."""

    alt_title: str | None = None
    """One of TMDB's other titles for it, to use instead of its own."""

    year: int | None = None
    """The year to use instead of TMDB's."""

    season: int | None = None
    episode: int | None = None
    """Numbering for a release whose filenames do not carry it."""

    episode_order: str | None = None
    """Which of TVDB's orderings (aired, DVD, absolute) the files are numbered
    in, by its id, instead of the one that fits them best."""

    episode_format: str | None = None
    """How episodes are named, by `EpisodeFormat` name, instead of following
    the ordering."""

    title_match: int | None = None
    """How alike, in percent, a file without episode numbers and an episode's
    title have to be to match. 0 matches none; None is `EpisodeMatcher`'s."""

    episode_map: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Which episodes a file holds, over what it was matched to: its `season`,
    `episodes` and `title`, by its label (`core.series.match.file_labels`)."""

    episode_claims: dict[str, dict[str, str]] = field(default_factory=dict)
    """One episode's edition, repack and so on, by its file's label, over what
    its name says. "" is a decision: it has none."""

    playlist: str | None = None
    """Which playlist (Blu-ray) or title set (DVD) of a disc is the release,
    for a disc with more than one main candidate."""

    rename: bool | None = None
    """Force renaming on or off. None follows the profile."""

    filename_token: str | None = None
    """Template the rename renders with, instead of the profile's."""

    token_overrides: dict[str, str] = field(default_factory=dict)
    """Forced values for file/title tokens, over what the filenames claim."""

    rename_choices: dict[str, Any] = field(default_factory=dict)
    """What the new name is built from (`RenameChoices`), over what was
    detected: edition, source, group and so on."""

    prompt_tokens: dict[str, str] = field(default_factory=dict)
    """Answers to the `prompt_*` tokens an NFO template asks for."""

    release_notes: str | None = None
    """Notes on this release, for the `release_notes` token of its NFOs."""

    encode_logs: str | None = None
    """The encode's log, for the `encode_logs` token of its NFOs, over what an
    input plugin gave or VideoForge recorded. "" is a decision: none."""

    screenshot_count: int | None = None
    """How many screenshots to generate, instead of the profile's count."""

    screenshot_dir: Path | None = None
    """Screenshots chosen beforehand, instead of generating any."""

    screenshot_urls: str | None = None
    """Screenshots that are online already: their links, as BBCode, HTML or
    plain addresses. Over `screenshot_dir`."""

    own_comparison: bool = False
    """The screenshots given beforehand are source/encode pairs, in turn."""

    image_host: str | None = None
    """Where every tracker's screenshots go, by name ("Pixhost", "Disabled").
    None uses each tracker's last-used host."""

    tracker_hosts: dict[str, str] = field(default_factory=dict)
    """One tracker's image host, by `TrackerSelection` name, over `image_host`."""

    tracker_templates: dict[str, str] = field(default_factory=dict)
    """One tracker's NFO template, by `TrackerSelection` name, instead of the
    profile's."""

    tracker_requests: dict[str, str] = field(default_factory=dict)
    """The request on a tracker's site that the upload fills, by tracker: its
    number or its page's address."""

    tracker_uploads: dict[str, bool] = field(default_factory=dict)
    """Whether it is uploaded to a tracker, by `TrackerSelection` name, or only
    the torrent and NFO are made, over what the profile says."""

    tracker_options: dict[str, dict[str, Any]] = field(default_factory=dict)
    """What an upload says of itself (promo, live or draft, anonymous), by
    `TrackerSelection` name and setting, over what the profile says. See
    `core.trackers.options`."""

    no_screenshots: bool = False

    picks: tuple[int, ...] = ()
    """Which of the generated screenshots to use, numbered from 1."""

    comparison_source: Path | None = None
    """The source the release was encoded from: screenshots are generated as
    source/encode comparisons against it."""

    comparison_script: Path | None = None
    """The encode's script, whose crop and resize the comparison applies."""

    crop: tuple[int, ...] = ()
    """What to cut off the source for a comparison: top, bottom, left, right.
    Over the script's and the profile's. All 0 is a decision: nothing."""

    re_sync: int = 0
    """Frames to move the source of a comparison by. Above 0 when the source
    is ahead of the encode."""

    review_screenshots: bool = False
    """Let a person choose the screenshots from a review page, instead of the
    automatic selection."""

    skip_dupe_check: bool = False
    """Upload without asking the trackers whether they already have this."""

    review: bool = False
    """Show what each tracker is about to be sent, and wait for a yes."""

    nfo_edits: dict[str, str] = field(default_factory=dict)
    """NFOs a person changed in a draft's review, by `TrackerSelection` name."""

    no_inject: bool = False
    """Upload without handing the torrent to any configured client."""

    save_path: str | None = None
    """Where qBittorrent finds the release, as qBittorrent sees it, instead of
    the profile's save location."""

    dry_run: bool = False
    """Resolve and report everything, then stop before changing anything."""

    plugin_options: dict[str, str] = field(default_factory=dict)
    """Settings for the profile's input plugin, by name, e.g. a folder it
    reads from. Never a secret: a request is saved with its job."""

    preset: str | None = None
    """The profile preset this request was filled from, for the record."""

    def templates(self) -> dict[TrackerSelection, str]:
        """`tracker_templates` by tracker."""
        return {
            TrackerSelection[name]: template
            for name, template in self.tracker_templates.items()
            if template
        }

    def uploads(self) -> dict[TrackerSelection, bool]:
        """`tracker_uploads` by tracker."""
        return {
            TrackerSelection[name]: given
            for name, given in self.tracker_uploads.items()
        }

    def requests(self) -> dict[TrackerSelection, str]:
        """`tracker_requests` by tracker, as numbers. Raises `ValueError` for a
        tracker that takes none, or for what is no request."""
        found: dict[TrackerSelection, str] = {}
        for name, given in self.tracker_requests.items():
            tracker = next(
                (
                    tracker
                    for tracker in FILLS_REQUESTS
                    if name.strip().casefold()
                    in {
                        code.casefold()
                        for code in (*tracker.short_names, str(tracker), tracker.name)
                    }
                ),
                None,
            )
            if tracker is None:
                known = ", ".join(sorted(map(str, FILLS_REQUESTS)))
                raise ValueError(
                    f"No request can be filled on {name!r} (trackers that can: {known})"
                )
            text = given.strip()
            if not text:
                continue
            number = re.fullmatch(
                r"(?:https?://\S+[?&]id=)?0*([1-9][0-9]*)(?:[&#]\S*)?", text
            )
            if number is None:
                raise ValueError(
                    f"Not a request on {tracker}: {given!r}. Give its number, or "
                    "its page's address"
                )
            found[tracker] = number[1]
        return found

    def to_dict(self) -> dict[str, Any]:
        document: dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, Path):
                value = str(value)
            elif isinstance(value, tuple):
                value = list(value)
            elif isinstance(value, dict):
                value = dict(value)
            document[item.name] = value
        return document

    @classmethod
    def from_dict(cls, document: dict[str, Any]) -> ReleaseRequest:
        """Rebuild a request. Unknown keys are ignored, missing ones defaulted."""
        known = {item.name for item in fields(cls)}
        values = {key: value for key, value in document.items() if key in known}
        if "path" not in values:
            raise ValueError("A release request needs a path")
        values["path"] = Path(values["path"])
        for name in ("screenshot_dir", "comparison_source", "comparison_script"):
            if values.get(name) is not None:
                values[name] = Path(values[name])
        if "trackers" in values:
            values["trackers"] = tuple(str(tracker) for tracker in values["trackers"])
        if "picks" in values:
            values["picks"] = tuple(int(pick) for pick in values["picks"])
        if "crop" in values:
            values["crop"] = tuple(int(side) for side in values["crop"])
        if "mode" in values:
            values["mode"] = AutomationMode(values["mode"])
        return cls(**values)
