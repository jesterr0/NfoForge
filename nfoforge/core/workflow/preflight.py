"""What can be checked about a run before any of its work is done.

A headless run reads MediaInfo, searches TMDB, renames files and generates
screenshots before it reaches the trackers. A request that names a tracker
the profile does not have, or an image host it cannot use, would otherwise be
refused only after all of that. Everything here depends on nothing but the
request and the profile, so it is checked first and reported all at once.

A resumed run is checked again, since the profile may have changed since the
job was saved, but only for what is still ahead of it: the release may have
been renamed and its screenshots taken, so the files those checks look for are
not expected to be where the request named them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any

from nfoforge.backend.template_selector import TemplateSelectorBackEnd
from nfoforge.core.disc import MISSING_BDINFO, DiscType
from nfoforge.core.trackers.image_hosts import available_image_hosts, find_image_host
from nfoforge.core.trackers.validate import (
    known_tracker_names,
    missing_nfo_templates,
    resolve_tracker_names,
    tracker_profile_problems,
    with_templates,
)
from nfoforge.core.workflow.decisions import DecisionKind
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.core.workflow.stages import Stage
from nfoforge.core.workflow.steps import (
    WorkflowError,
    collect_input,
    comparison_pair,
    input_plugin,
    pasted_images,
    screenshot_dir_images,
)
from nfoforge.enums.automation import AutomationMode
from nfoforge.enums.tracker_selection import TrackerSelection

if TYPE_CHECKING:
    from nfoforge.config.config import ConfigManager

UnresolvedPromptTokens = Callable[
    [Iterable[TrackerSelection], Mapping[str, str]], list[str]
]


def preflight_problems(
    request: ReleaseRequest,
    config: ConfigManager,
    *,
    screenshots: bool,
    answers: Mapping[str, Any],
    unresolved_prompt_tokens: UnresolvedPromptTokens,
    template_selector: TemplateSelectorBackEnd | None = None,
    from_stage: Stage = Stage.INPUT,
) -> list[str]:
    """Every reason `request` cannot succeed that is knowable up front.

    `screenshots` is whether the run will take screenshots at all; the image
    host and screenshot options only matter when it will. `from_stage` is
    where the run starts, which is later than input when a job is resumed.
    """
    settings = config.settings
    problems: list[str] = []
    stages = list(Stage)
    shooting_ahead = stages.index(from_stage) <= stages.index(Stage.SCREENSHOTS)

    try:
        plugin_input = input_plugin(config) is not None
    except WorkflowError as error:
        problems.append(str(error))
        plugin_input = True

    # an input plugin reads the path its own way, so only it can judge it
    if from_stage is Stage.INPUT and not plugin_input:
        # A disc with several main candidates is a question, not a problem:
        # only a run with nobody to ask is refused over it here, where the
        # candidates can still be listed.
        playlist = request.playlist or answers.get(str(DecisionKind.PLAYLIST))
        try:
            files, disc = collect_input(
                request.path.expanduser(),
                str(playlist) if playlist else None,
                request.mode is AutomationMode.UNATTENDED,
            )
        except WorkflowError as error:
            problems.append(str(error))
        else:
            if (
                disc is not None
                and disc.disc_type is DiscType.BDMV
                and not settings.dependencies.bdinfo
            ):
                problems.append(MISSING_BDINFO)
            try:
                comparison_pair(request, files, disc)
            except WorkflowError as error:
                problems.append(str(error))

    trackers = _tracker_problems(
        request, settings, problems, template_selector or TemplateSelectorBackEnd()
    )

    if screenshots:
        if request.screenshot_urls:
            if shooting_ahead:
                try:
                    pasted_images(request.screenshot_urls)
                except WorkflowError as error:
                    problems.append(str(error))
        elif request.screenshot_dir is not None:
            if shooting_ahead:
                try:
                    screenshot_dir_images(request.screenshot_dir)
                except WorkflowError as error:
                    problems.append(str(error))
        elif request.screenshot_count is not None and request.screenshot_count < 1:
            problems.append("The screenshot count must be at least 1")
        if (
            request.review_screenshots
            and shooting_ahead
            and request.screenshot_dir is None
            and not request.screenshot_urls
            and request.mode is AutomationMode.UNATTENDED
            and str(DecisionKind.SCREENSHOT_PICK) not in answers
        ):
            problems.append(
                "--review-screenshots needs somebody to pick: use --mode safe "
                "(answer later) or interactive, or pass --answer "
                "screenshot_pick=auto"
            )
        if request.image_host is not None:
            try:
                find_image_host(
                    request.image_host,
                    available_image_hosts(settings, config.plugin_manager),
                )
            except ValueError as error:
                problems.append(str(error))

    if (
        request.review
        and not request.dry_run
        and request.mode is AutomationMode.UNATTENDED
        and str(DecisionKind.OVERVIEW) not in answers
    ):
        problems.append(
            "--review needs somebody to look: use --mode safe (answer later) or "
            "interactive, or leave it out"
        )

    try:
        request.requests()
    except ValueError as error:
        problems.append(str(error))

    # only an unattended run is refused over a missing answer; an interactive
    # run asks at upload and a safe one saves a job that can be answered later
    if (
        trackers
        and request.mode is AutomationMode.UNATTENDED
        and str(DecisionKind.PROMPT_TOKENS) not in answers
    ):
        unanswered = unresolved_prompt_tokens(trackers, request.prompt_tokens)
        if unanswered:
            problems.append(
                "The NFO templates ask for: "
                + ", ".join(unanswered)
                + " (pass --token NAME=VALUE for each)"
            )
    return problems


def _tracker_problems(
    request: ReleaseRequest,
    settings: Any,
    problems: list[str],
    template_selector: TemplateSelectorBackEnd,
) -> list[TrackerSelection]:
    """Add what is wrong with the named trackers to `problems`.

    Returns the trackers, or nothing when any of them has a problem, since the
    later checks read their templates.
    """
    if not request.trackers:
        problems.append(
            "No trackers were named for this release (pass --trackers, or a "
            "preset that names them)"
        )
        return []
    tracker_map = with_templates(settings.trackers.by_selection(), request.templates())
    trackers, unknown = resolve_tracker_names(
        request.trackers, tracker_map, settings.trackers.order
    )
    if unknown:
        problems.append(
            f"Unknown tracker(s): {', '.join(unknown)} "
            f"(known trackers: {known_tracker_names(tracker_map)})"
        )
    found = [
        *tracker_profile_problems(trackers, tracker_map, template_selector),
        *(
            f"{tracker}: no NFO template is assigned"
            for tracker in missing_nfo_templates(trackers, tracker_map)
        ),
    ]
    problems.extend(found)
    return [] if unknown or found else trackers
