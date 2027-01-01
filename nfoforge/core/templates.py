"""NFO templates, for a page that edits them: the files, who uses each, and
what one makes of an example release.

The files are the user's own and shared by every profile; which tracker uses
which is a setting of each profile (`tracker.*.nfo_template`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import inspect
from pathlib import Path
import re
from typing import Any, cast

from jinja2 import Environment
from jinja2.exceptions import TemplateError, TemplateSyntaxError
import tomlkit
from tomlkit.exceptions import ParseError

from nfoforge.backend.template_selector import (
    DEF_MV_TEMPLATE,
    DEF_SERIES_TEMPLATE,
    TEMPLATE_SUFFIX,
    TemplateSelectorBackEnd,
)
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.utils import (
    example_parsed_movie_data as movie_data,
    example_parsed_series_data as series_data,
)
from nfoforge.config.models import AppConfig
from nfoforge.config.persistence import atomic_write_text
from nfoforge.context.factory import create_processing_context
from nfoforge.core.settings_text import TRACKER_TABLES
from nfoforge.enums.media_type import MediaType
from nfoforge.plugins.manager import PluginManager
from nfotokens.tokens import NfoToken, Tokens, TokenType
from nfotokens.utils.filename_claims import detect_filename_claims
from nfotokens.utils.media_info_utils import (
    cache_full_mi_str,
    cache_mediainfo_obj,
)
from nfotokens.utils.token_utils import get_prompt_tokens
from nfotokens.utils.token_validation import find_unknown_tokens

STARTERS: Mapping[MediaType, str] = {
    MediaType.MOVIE: DEF_MV_TEMPLATE,
    MediaType.SERIES: DEF_SERIES_TEMPLATE,
}

# where a deleted template goes, inside the templates folder; only files
# directly in that folder are templates
DELETED_FOLDER = "deleted"

_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")


class TemplateProblem(Exception):
    """A template that cannot be read or written; the message says why."""


class TemplateMissing(TemplateProblem):
    pass


class TemplateConflict(TemplateProblem):
    """The file is not the one the page read, or the name is taken."""


@dataclass(slots=True)
class Template:
    name: str
    text: str
    version: str


def _version(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def is_file_name(name: str) -> bool:
    """Whether a file can be called this, on any system."""
    return not (
        not name
        or len(name) > 120
        or name.startswith(".")
        or name.endswith(".")
        or _BAD_NAME.search(name)
        or _RESERVED.fullmatch(name)
    )


def _checked(name: str) -> str:
    name = name.strip()
    if not is_file_name(name):
        raise TemplateProblem(
            "A template's name is a file name: it can't be blank, start or end "
            'with a dot, or have any of < > : " / \\ | ? *'
        )
    return name


def template_names() -> list[str]:
    return sorted(TemplateSelectorBackEnd().load_templates(), key=str.casefold)


def _path(name: str) -> Path:
    """The file of a template that exists, only ever by its listed name."""
    path = TemplateSelectorBackEnd().load_templates().get(name)
    if path is None:
        raise TemplateMissing(f"There is no template named {name!r}")
    return path


def read(name: str) -> Template:
    path = _path(name)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise TemplateProblem(f"Could not read {path}: {error}") from error
    return Template(name=name, text=text, version=_version(text))


def create(name: str, text: str) -> Template:
    name = _checked(name)
    path = TemplateSelectorBackEnd().template_dir / f"{name}{TEMPLATE_SUFFIX}"
    if path.exists():
        raise TemplateConflict(f"There is already a template named {name!r}")
    _write(path, text)
    return read(name)


def save(name: str, text: str, version: str) -> Template:
    if read(name).version != version:
        raise TemplateConflict(
            f"{name} changed on disk since this page read it. Copy your text, "
            "reload the template, then make your changes again."
        )
    _write(_path(name), text)
    return read(name)


def _write(path: Path, text: str) -> None:
    try:
        atomic_write_text(path, text.replace("\r\n", "\n"))
    except OSError as error:
        raise TemplateProblem(f"Could not save {path}: {error}") from error


def delete(name: str) -> Path:
    """Take a template out of use. The file is kept in the `deleted` folder;
    its new path is returned."""
    path = _path(name)
    kept = path.parent / DELETED_FOLDER
    target = kept / f"{path.stem}.{datetime.now():%Y%m%d-%H%M%S-%f}{TEMPLATE_SUFFIX}"
    try:
        kept.mkdir(exist_ok=True)
        path.rename(target)
    except OSError as error:
        raise TemplateProblem(f"Could not delete {path}: {error}") from error
    return target


def rename(name: str, new: str) -> str:
    """Give a template's file another name; returns it as it was written.
    Whatever names the template is for the caller to change."""
    path, new = _path(name), _checked(new)
    target = path.with_name(f"{new}{TEMPLATE_SUFFIX}")
    # only its case may change, where that is the same file
    if target.exists() and not target.samefile(path):
        raise TemplateConflict(f"There is already a template named {new!r}")
    try:
        path.rename(target)
    except OSError as error:
        raise TemplateProblem(f"Could not rename {path}: {error}") from error
    return new


def used_by(profiles: Mapping[str, Path]) -> dict[str, list[tuple[str, str]]]:
    """Each template's users in `profiles` (name -> file), as (profile,
    tracker). Read from the files, so a profile that does not load counts."""
    found: dict[str, list[tuple[str, str]]] = {}
    for profile, path in profiles.items():
        try:
            document = tomlkit.parse(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ParseError):
            continue
        trackers = document.get("tracker")
        if not isinstance(trackers, Mapping):
            continue
        for key, tracker in TRACKER_TABLES.items():
            table = trackers.get(key)
            template = table.get("nfo_template") if isinstance(table, Mapping) else None
            if template:
                found.setdefault(str(template), []).append((profile, str(tracker)))
    return found


def tokens() -> list[dict[str, str]]:
    """Every built-in token once, in the order they are defined. One that is
    both kinds is a file token: those work in NFOs too."""
    found: dict[str, dict[str, str]] = {}
    for token in vars(Tokens).values():
        if not isinstance(token, TokenType):
            continue
        name = token.token[1:-1]
        if name in found and isinstance(token, NfoToken):
            continue
        found[name] = {
            "name": name,
            "description": token.description,
            "type": "NfoToken" if isinstance(token, NfoToken) else "FileToken",
        }
    return list(found.values())


def plugin_helpers(settings: AppConfig, plugins: PluginManager) -> list[dict[str, str]]:
    """What the profile's plugins add to a template: their Jinja functions and
    filters, with how each is written."""
    enabled = settings.general.enable_plugins
    found = []
    for kind, helpers in (
        ("function", plugins.jinja2_functions(enabled=enabled)),
        ("filter", plugins.jinja2_filters(enabled=enabled)),
    ):
        for name, helper in sorted(helpers.items()):
            about = (inspect.getdoc(helper) or "").partition("\n")[0].strip()
            found.append(
                {
                    "name": name,
                    "kind": kind,
                    "arguments": _arguments(helper, piped=kind == "filter"),
                    "description": about,
                }
            )
    return found


def _arguments(helper: Callable[..., Any], *, piped: bool) -> str:
    """The parameters as they are written, e.g. "(text, limit=3)". Blank when
    they cannot be told, as of some compiled plugins, or there are none. A
    filter's first is what is piped into it."""
    try:
        parameters = list(inspect.signature(helper).parameters.values())
    except (TypeError, ValueError):
        return ""
    if piped:
        parameters = parameters[1:]
    if not parameters:
        return "" if piped else "()"
    shown = [
        str(parameter.replace(annotation=inspect.Parameter.empty))
        for parameter in parameters
    ]
    return f"({', '.join(shown)})"


@dataclass(slots=True)
class Preview:
    output: str = ""
    error: str | None = None
    line: int | None = None
    """The template's line the error is on, when that is known."""
    unknown: list[str] = field(default_factory=list)
    """Names no token has: they render as nothing."""
    prompts: list[str] = field(default_factory=list)
    """The `prompt_*` tokens it asks for at upload."""


def fill(
    text: str,
    environment: Environment,
    user_tokens: Mapping[str, str],
    make: Callable[[Sequence[str]], str | None],
) -> Preview:
    """What `make` renders of `text`, given the prompt tokens it asks for, with
    what is wrong with it said rather than raised."""
    names = list(get_prompt_tokens(text))
    found = Preview(
        prompts=names,
        unknown=sorted(find_unknown_tokens(text, environment, user_tokens)),
    )
    # an empty template is no error, but the replacer has nothing to work on
    if not text.strip():
        return found
    try:
        found.output = make(names) or ""
    except TemplateSyntaxError as error:
        found.error, found.line = error.message or "Syntax error", error.lineno
    except TemplateError as error:
        found.error = str(error) or type(error).__name__
    except Exception as error:
        # a filter given something it cannot take, and the like
        found.error = f"{type(error).__name__}: {error}"
    return found


def preview(
    text: str,
    media_type: MediaType,
    settings: AppConfig,
    plugins: PluginManager,
    prompts: Mapping[str, str] | None = None,
) -> Preview:
    """`text` filled in from the example movie or series episode. Screenshots
    are stand-ins, and a token replacer plugin is not run: it works on a real
    release."""
    context = create_processing_context(settings, plugins)
    user_tokens = {
        name: value for name, (value, _) in settings.user_tokens.tokens.items()
    }
    if media_type is MediaType.SERIES:
        data: Any = series_data
        stem, claims = series_data.EXAMPLE_FILE_NAME_1.stem, settings.series.claims
        more: dict[str, Any] = {
            "season_number": 1,
            "season_end": 1,
            "episode_number": 1,
            "multi_episode_style": settings.series.multi_episode_style,
        }
    else:
        data = movie_data
        stem, claims = movie_data.EXAMPLE_FILE_NAME.stem, settings.movie.claims
        more = {}
    overrides = detect_filename_claims(
        [stem], claims, context.custom_edition_info
    ).as_override_tokens()
    # the example is no file on disk: its MediaInfo is registered as a restored
    # job's is, before each preview since a run starting clears it
    example_file = cast(Path, data.EXAMPLE_MEDIA_INPUT_PAYLOAD.input_path)
    cache_full_mi_str(example_file, data.EXAMPLE_MEDIAINFO_OUTPUT_STR)
    cache_mediainfo_obj(example_file, data.EXAMPLE_MEDIAINFO_OBJ)
    # the payloads a template can reach by name, those of the example
    engine = context.jinja_engine
    engine.add_global("nf_media_input_payload", data.EXAMPLE_MEDIA_INPUT_PAYLOAD, True)
    engine.add_global("nf_media_search_payload", data.EXAMPLE_SEARCH_PAYLOAD, True)
    given = prompts or {}

    def make(names: Sequence[str]) -> str | None:
        output = TokenReplacer(
            media_input_obj=data.EXAMPLE_MEDIA_INPUT_PAYLOAD,
            media_search_obj=data.EXAMPLE_SEARCH_PAYLOAD,
            jinja_engine=context.jinja_engine,
            token_string=text,
            releasers_name=settings.general.releasers_name,
            group_tag=settings.general.release_group,
            dummy_screen_shots=True,
            release_notes="Notes given with the upload.",
            encode_logs="The encode's log.",
            title_clean_rules=settings.global_management.title_clean_rules,
            video_dynamic_range=settings.global_management.video_dynamic_range,
            override_tokens=overrides,
            user_tokens=user_tokens
            | {name: given.get(name) or f"[{name}]" for name in names},
            **more,
        ).get_output()
        return output if isinstance(output, str) else None

    return fill(text, engine.environment, user_tokens, make)
