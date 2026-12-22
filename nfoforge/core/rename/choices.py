"""The claims a release's new name is built from, shared by movies and series.

The Rename pages hold these in their combo boxes and let the user change them;
a headless run takes them as detected. Stage 1 (detection) is
`detect_filename_claims`. This is stage 2: the claims the rename actually
uses, and the override tokens they become.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields, replace
import re
from typing import TYPE_CHECKING, Any

from nfoforge.backend.tokens import TokenSelection
from nfoforge.backend.utils.filename_claims import (
    PER_FILE_CLAIM_KEYS,
    FilenameClaims,
)
from nfoforge.backend.utils.rename_normalizations import (
    EDITION_INFO,
    FRAME_SIZE_INFO,
    LOCALIZATION_INFO,
    RE_RELEASE_INFO,
    RenameNormalization,
)
from nfoforge.backend.utils.resolution import VideoResolutionAnalyzer
from nfoforge.backend.utils.streaming_services import STREAMING_SERVICE_CHOICES
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.rename import QualitySelection
from nfoforge.payloads.media_inputs import MediaInputPayload

if TYPE_CHECKING:
    from nfoforge.config.models import AppConfig

DISC_QUALITIES = frozenset(
    {QualitySelection.DVD, QualitySelection.BLURAY, QualitySelection.UHD_BLURAY}
)
"""Only a disc source can be a REMUX."""

WEB_QUALITIES = frozenset({QualitySelection.WEB_DL, QualitySelection.WEB_RIP})
"""Only a web source can carry a streaming service."""

_SD_QUALITIES = frozenset({QualitySelection.DVD, QualitySelection.SDTV})

_OFFERED = {
    "edition": {item.normalized for item in EDITION_INFO},
    "frame_size": {item.normalized for item in FRAME_SIZE_INFO},
    "localization": {item.normalized for item in LOCALIZATION_INFO},
    "re_release": {item.normalized for item in RE_RELEASE_INFO},
    "streaming_service": set(STREAMING_SERVICE_CHOICES),
}
"""The values each choice can take -- what the Rename pages' combos offer."""


REPACK_REASONS = (
    "Repacked to correct filename",
    "Repacked due to subtitle issue",
    "Repacked to fix aspect ratio issue",
    "Repacked due to audio issues",
    "Repacked due to problem with file",
)

PROPER_REASONS = (
    "Proper for superior audio quality",
    "Proper for superior video quality",
    "Proper for superior video and audio quality",
)


@dataclass(slots=True)
class RenameChoices:
    """The claims a release's new name is built from."""

    edition: str = ""
    frame_size: str = ""
    localization: str = ""
    re_release: str = ""
    streaming_service: str = ""
    remux: bool = False
    hybrid: bool = False
    quality: QualitySelection | None = None
    release_group: str = ""
    """Blank is a decision: this release carries no group."""
    repack_reason: str = ""
    proper_reason: str = ""
    # full disc only: where the disc was released, and by whom
    region: str = ""
    distributor: str = ""


def _offered(field: str, value: str) -> str:
    return value if value in _OFFERED[field] else ""


def claim_problem(claim: str, value: Any) -> str | None:
    """Why one episode's `claim` cannot be `value`, or None if it can. "" always
    can. An edition can be any text, as on the Rename pages."""
    if claim not in PER_FILE_CLAIM_KEYS:
        return f"Not something an episode has: {claim!r}"
    if not isinstance(value, str):
        return f"{claim} takes text, not {value!r}"
    offered = {"remux": {"REMUX"}, "hybrid": {"HYBRID"}, **_OFFERED}[claim]
    if value and claim != "edition" and value not in offered:
        return f"Not a value of {claim}: {value!r}"
    return None


def excluded_claims(quality: QualitySelection | None) -> frozenset[str]:
    """What a release from this source cannot claim: REMUX needs a disc, a
    service needs web."""
    if quality is None:
        return frozenset()
    excluded = {
        "remux": quality not in DISC_QUALITIES,
        "streaming_service": quality not in WEB_QUALITIES,
    }
    return frozenset(name for name, out in excluded.items() if out)


def normalize_choices(choices: RenameChoices) -> RenameChoices:
    """Apply the rules between choices: REMUX needs a disc, a service needs web."""
    excluded = excluded_claims(choices.quality)
    if "remux" in excluded:
        choices.remux = False
    if "streaming_service" in excluded:
        choices.streaming_service = ""
    return choices


def offered_choices(
    custom_editions: Iterable[RenameNormalization] = (),
) -> dict[str, list[Any]]:
    """What each choice can be picked from, for a page. `quality` says which
    sources a REMUX or a streaming service goes with."""
    return {
        "edition": [item.normalized for item in (*EDITION_INFO, *custom_editions)],
        "frame_size": [item.normalized for item in FRAME_SIZE_INFO],
        "localization": [item.normalized for item in LOCALIZATION_INFO],
        "re_release": [item.normalized for item in RE_RELEASE_INFO],
        "streaming_service": list(STREAMING_SERVICE_CHOICES),
        "quality": [
            {
                "value": quality.name,
                "label": str(quality),
                "disc": quality in DISC_QUALITIES,
                "web": quality in WEB_QUALITIES,
            }
            for quality in QualitySelection
        ],
        "repack_reason": list(REPACK_REASONS),
        "proper_reason": list(PROPER_REASONS),
    }


def with_choices(choices: RenameChoices, given: Mapping[str, Any]) -> RenameChoices:
    """`choices` with the ones a person set in place of the detected.

    `given` is JSON: `quality` by name ("BLURAY") or label, "" for none; the
    others as they are. Raises ValueError for a choice or a value that is not one.
    """
    kinds = {
        item.name: type(getattr(RenameChoices(), item.name)) for item in fields(choices)
    }
    values: dict[str, Any] = {}
    for name, value in given.items():
        if name not in kinds:
            raise ValueError(f"Not a rename choice: {name!r}")
        if name == "quality":
            values[name] = _quality(value)
        elif not isinstance(value, kinds[name]):
            wanted = "true or false" if kinds[name] is bool else "text"
            raise ValueError(f"{name} takes {wanted}, not {value!r}")
        else:
            values[name] = value
    return normalize_choices(replace(choices, **values))


def _quality(value: Any) -> QualitySelection | None:
    if value is None or value == "":
        return None
    for quality in QualitySelection:
        if str(value).casefold() in {quality.name.casefold(), str(quality).casefold()}:
            return quality
    raise ValueError(f"Not a source: {value!r}")


def choices_to_dict(choices: RenameChoices) -> dict[str, Any]:
    """`choices` as JSON, in the form `with_choices` takes."""
    document = {item.name: getattr(choices, item.name) for item in fields(choices)}
    document["quality"] = choices.quality.name if choices.quality else ""
    return document


def choices_from_claims(
    claims: FilenameClaims,
    quality: QualitySelection | None,
    context: ProcessingContext,
    settings: AppConfig,
) -> RenameChoices:
    """Turn detected claims into choices, as the Rename pages pre-fill them.

    Only values the pages' combos offer are kept. A plugin-supplied
    localization beats the filename, and is not gated by the claim switches
    (it is evidence from elsewhere). The configured group tag beats the
    detected source group.
    """
    plugin_localization = _offered(
        "localization",
        context.shared_data.dynamic_data.get("localization_override") or "",
    )
    return normalize_choices(
        RenameChoices(
            edition=_offered("edition", claims.edition),
            frame_size=_offered("frame_size", claims.frame_size),
            localization=plugin_localization
            or _offered("localization", claims.localization),
            re_release=_offered("re_release", claims.re_release),
            streaming_service=_offered("streaming_service", claims.streaming_service),
            remux=bool(claims.remux),
            hybrid=bool(claims.hybrid),
            quality=quality,
            release_group=settings.general.release_group or claims.release_group,
        )
    )


def common_value[T](values: Iterable[T]) -> T | None:
    """The one value every item agrees on, or None if they disagree."""
    distinct = set(values)
    return next(iter(distinct)) if len(distinct) == 1 else None


def rename_override_tokens(choices: RenameChoices) -> dict[str, str]:
    """The override tokens a rename renders with.

    An empty choice is left out, so the token falls back to its own reading;
    `release_group` is always present, because a blank group is a decision.
    """
    tokens = {
        "edition": choices.edition.strip(),
        "frame_size": choices.frame_size,
        "localization": choices.localization,
        "re_release": choices.re_release,
        "streaming_service": choices.streaming_service,
        "source": str(choices.quality) if choices.quality else "",
        "remux": "REMUX" if choices.remux else "",
        "hybrid": "HYBRID" if choices.hybrid else "",
        "region": choices.region.strip(),
        "distributor": choices.distributor.strip(),
    }
    result = {name: value for name, value in tokens.items() if value}
    result["release_group"] = choices.release_group.strip()
    return result


def file_user_tokens(settings: AppConfig) -> dict[str, str]:
    """The user-defined tokens that apply to filenames."""
    return {
        name: value
        for name, (value, kind) in settings.user_tokens.tokens.items()
        if TokenSelection(kind) is TokenSelection.FILE_TOKEN
    }


def quality_problem(
    quality: QualitySelection | None, media_input: MediaInputPayload
) -> str | None:
    """Why `quality` cannot describe this release, or None if it can.

    DVD and SDTV are standard definition, so a release above 576p cannot be
    either. Raises `FileNotFoundError` when the release's MediaInfo is missing.
    """
    if quality not in _SD_QUALITIES:
        return None
    first_file = media_input.require_first_file()
    mediainfo = (
        media_input.file_list_mediainfo.get(first_file)
        if media_input.file_list_mediainfo
        else None
    )
    if not mediainfo:
        raise FileNotFoundError("Failed to parse MediaInfo")
    resolution = VideoResolutionAnalyzer(mediainfo).get_resolution(remove_scan=True)
    if resolution and int(resolution) > 576:
        return f"Cannot utilize quality {quality} with a resolution above 576p."
    return None


def record_overrides(
    context: ProcessingContext,
    choices: RenameChoices,
    override_tokens: dict[str, Any],
) -> None:
    """Record the rename's claims on the run, for the NFO and tracker titles."""
    dynamic_data = context.shared_data.dynamic_data
    if choices.edition:
        dynamic_data["edition_override"] = choices.edition
    if choices.frame_size:
        dynamic_data["frame_size_override"] = choices.frame_size
    dynamic_data["override_tokens"] = override_tokens


_REASON_GLOBALS = tuple(
    f"{name}_{part}"
    for name in ("repack", "proper")
    for part in ("reason", "n", "pattern")
)


def record_reasons(
    context: ProcessingContext, choices: RenameChoices, output_name: str | None
) -> None:
    """Give the NFO templates the repack or proper reason, in place of any
    recorded before.

    With the release's one name, the repack/proper number is read out of it. A
    pack has no single name (None), so the pattern is recorded instead, for each
    episode's to match.
    """
    engine = context.jinja_engine
    engine.reset_specific_globals(_REASON_GLOBALS)
    for name, reason in (
        ("repack", choices.repack_reason),
        ("proper", choices.proper_reason),
    ):
        if not reason:
            continue
        pattern = rf"({name}\d*)"
        engine.add_global(f"{name}_reason", reason, True)
        if output_name is None:
            engine.add_global(f"{name}_pattern", pattern, True)
        elif match := re.search(pattern, output_name, flags=re.I):
            engine.add_global(f"{name}_n", match.group(1), True)
        # only one of the two applies to a release
        break
