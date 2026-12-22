"""NFO templates (`nfoforge.core.templates`), and what a profile's name
settings and templates make of an example release while they are edited.

Which tracker uses a template is a setting like any other, saved with the
rest; only the files are written here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from nfoforge.config.models import AppConfig
from nfoforge.config.paths import default_paths
from nfoforge.config.persistence import atomic_write_text
from nfoforge.core import templates
from nfoforge.core.name_examples import (
    EXAMPLE_FILES,
    EXAMPLE_TITLE,
    clean_title,
    name_examples,
)
from nfoforge.core.profile_settings import (
    SettingsConflict,
    SettingsError,
    draft_settings,
    read_form,
    save_changes,
)
from nfoforge.enums.media_type import MediaType
from nfoforge.plugins.index import IndexProblem
from nfoforge.plugins.manager import PluginManager
from nfoforge.plugins.store import PluginStore
from nfoforge.server.drafts import Drafts
from nfoforge.server.profiles import ProfileNotFound, Profiles, ProfileUnavailable
from nfoforge.server.routes.drafts import _draft as _release, drafts_of, refusals
from nfoforge.server.routes.settings import _profile_path

router = APIRouter(prefix="/api")

_KINDS = {"movie": MediaType.MOVIE, "series": MediaType.SERIES}
# a template is a page of text; this only stops a mistake
_LONGEST = 1_000_000


def _failed(error: templates.TemplateProblem) -> HTTPException:
    if isinstance(error, templates.TemplateMissing):
        return HTTPException(404, str(error))
    if isinstance(error, templates.TemplateConflict):
        return HTTPException(409, str(error))
    return HTTPException(422, str(error))


def _plugins(request: Request, name: str) -> PluginManager:
    """The profile's plugins; none when it does not load as it is saved."""
    profiles: Profiles = request.app.state.profiles
    try:
        return profiles.load(name).plugin_manager
    except (ProfileNotFound, ProfileUnavailable):
        return PluginManager()


def _draft(request: Request, name: str, changes: dict[str, Any]) -> AppConfig:
    try:
        return draft_settings(name, _profile_path(request, name), changes)
    except SettingsError as error:
        raise HTTPException(422, str(error)) from None


def _users(request: Request) -> dict[str, list[tuple[str, str]]]:
    folder = default_paths().user_configs
    names = request.app.state.profiles.names()
    return templates.used_by({name: folder / f"{name}.toml" for name in names})


class ExamplesBody(BaseModel):
    changes: dict[str, Any] = Field(default_factory=dict)
    """Settings changed on the page and not saved yet."""
    title: str = EXAMPLE_TITLE
    """The title to try the clean-up rules on."""


@router.post("/profiles/{name}/settings/examples")
def examples(request: Request, name: str, body: ExamplesBody) -> dict[str, Any]:
    """The names the profile gives an example release, `changes` included.
    Saves nothing."""
    settings = _draft(request, name, body.changes)
    return {
        "files": EXAMPLE_FILES,
        "names": name_examples(settings, _plugins(request, name)),
        "title": body.title,
        "clean_title": clean_title(settings, body.title),
    }


@router.get("/tokens")
def tokens() -> list[dict[str, str]]:
    return templates.tokens()


@router.get("/profiles/{name}/template-helpers")
def helpers(request: Request, name: str) -> list[dict[str, str]]:
    """The Jinja functions and filters the profile's plugins add; none when it
    does not load."""
    profiles: Profiles = request.app.state.profiles
    try:
        config = profiles.load(name)
    except (ProfileNotFound, ProfileUnavailable):
        return []
    return templates.plugin_helpers(config.settings, config.plugin_manager)


@router.get("/templates")
def listing(request: Request) -> dict[str, Any]:
    """Every template, with the profiles and trackers that use it."""
    users = _users(request)
    return {
        "folder": str(default_paths().templates),
        "templates": [
            {
                "name": name,
                "used_by": [
                    {"profile": profile, "tracker": tracker}
                    for profile, tracker in users.get(name, [])
                ],
            }
            for name in templates.template_names()
        ],
    }


def _as_dict(template: templates.Template) -> dict[str, str]:
    return {
        "name": template.name,
        "text": template.text,
        "version": template.version,
    }


class NewTemplate(BaseModel):
    name: str
    kind: Literal["movie", "series"] = "movie"
    text: str | None = Field(default=None, max_length=_LONGEST)
    """A copy's text; left out, the starting template for `kind`."""


@router.post("/templates")
def create(body: NewTemplate) -> dict[str, str]:
    text = templates.STARTERS[_KINDS[body.kind]] if body.text is None else body.text
    try:
        return _as_dict(templates.create(body.name, text))
    except templates.TemplateProblem as error:
        raise _failed(error) from None


@router.get("/templates-offered")
def offered(request: Request) -> list[dict[str, str]]:
    """The templates the plugin repositories have. One that cannot be read now
    is said to be so where the repositories are listed."""
    store: PluginStore = request.app.state.plugins
    return sorted(
        (
            {
                "name": template.name,
                "summary": template.summary,
                "author": template.author,
                "repository": read.repository.url,
                "repository_name": read.index.name,
            }
            for read in store.repositories.read_all()
            if read.index
            for template in read.index.templates
        ),
        key=lambda row: row["name"].casefold(),
    )


@router.get("/templates-offered/text")
def offered_text(request: Request, repository: str, name: str) -> dict[str, str]:
    """One of them, to be read before it is added."""
    store: PluginStore = request.app.state.plugins
    try:
        return {"text": store.repositories.template(repository, name)}
    except IndexProblem as error:
        raise HTTPException(409, str(error)) from None


@router.get("/templates/{template}")
def read(template: str) -> dict[str, str]:
    try:
        return _as_dict(templates.read(template))
    except templates.TemplateProblem as error:
        raise _failed(error) from None


class TemplateText(BaseModel):
    text: str = Field(max_length=_LONGEST)
    version: str


@router.put("/templates/{template}")
def save(template: str, body: TemplateText) -> dict[str, str]:
    try:
        return _as_dict(templates.save(template, body.text, body.version))
    except templates.TemplateProblem as error:
        raise _failed(error) from None


@router.delete("/profiles/{name}/templates/{template}")
def delete(request: Request, name: str, template: str) -> dict[str, Any]:
    """Delete a template, leaving this profile's trackers that used it with
    none. Refused while another profile uses it."""
    path = _profile_path(request, name)
    others = sorted(
        {profile for profile, _ in _users(request).get(template, []) if profile != name}
    )
    if others:
        raise HTTPException(
            409, f"{template} is also used by the profile {', '.join(others)}"
        )
    try:
        templates.read(template)
        form = read_form(name, path)
        clear = {
            field.path: ""
            for field in form.fields().values()
            if field.path.endswith(".nfo_template") and field.value == template
        }
        if clear:
            save_changes(name, path, form.version, clear)
        kept = templates.delete(template)
    except templates.TemplateProblem as error:
        raise _failed(error) from None
    except SettingsError as error:
        raise HTTPException(422, str(error)) from None
    return {"kept": str(kept), "cleared": len(clear)}


class NewName(BaseModel):
    name: str


@router.post("/templates/{template}/rename")
def rename(request: Request, template: str, body: NewName) -> dict[str, Any]:
    """Rename a template, and name it so in every profile and draft that uses
    it. Nothing is renamed when one of the profiles can't be changed."""
    drafts: Drafts = request.app.state.drafts
    if (going := drafts.blocked_by()) is not None:
        raise HTTPException(409, f"{going} is being uploaded. Rename it after that")
    old = template
    before: dict[Path, bytes] = {}
    try:
        forms = [
            read_form(profile, _profile_path(request, profile))
            for profile in {profile for profile, _ in _users(request).get(old, [])}
        ]
        new = templates.rename(old, body.name)
        try:
            for form in forms:
                kept = form.path.read_bytes()
                save_changes(
                    form.profile,
                    form.path,
                    form.version,
                    {
                        field.path: new
                        for field in form.fields().values()
                        if field.path.endswith(".nfo_template") and field.value == old
                    },
                )
                before[form.path] = kept
        except (SettingsError, SettingsConflict, OSError):
            for path, data in before.items():
                atomic_write_text(path, data.decode("utf-8"))
            templates.rename(new, old)
            raise
    except templates.TemplateProblem as error:
        raise _failed(error) from None
    except (SettingsError, SettingsConflict, OSError) as error:
        raise HTTPException(422, f"Not renamed: {error}") from None
    profiles: Profiles = request.app.state.profiles
    for profile in profiles.names():
        try:
            drafts.rename_template(profiles.load(profile), old, new)
        except (ProfileNotFound, ProfileUnavailable):
            continue  # its drafts can't be opened either
    return {"name": new, "profiles": sorted(form.profile for form in forms)}


class PreviewBody(BaseModel):
    text: str = Field(max_length=_LONGEST)
    kind: Literal["movie", "series"] = "movie"
    prompts: dict[str, str] = Field(default_factory=dict)
    changes: dict[str, Any] = Field(default_factory=dict)
    draft: str | None = None
    """The draft to fill it in from in place of an example. It goes by the
    profile as it is saved, not by `changes`."""
    template: str = ""
    """The template's name, to pick a tracker of the draft that uses it."""


@router.post("/profiles/{name}/templates/preview")
def preview(request: Request, name: str, body: PreviewBody) -> dict[str, Any]:
    """A template's text filled in from an example release, or from a draft."""
    tracker, waiting = None, False
    if body.draft is None:
        settings = _draft(request, name, body.changes)
        found = templates.preview(
            body.text,
            _KINDS[body.kind],
            settings,
            _plugins(request, name),
            body.prompts,
        )
    else:
        release = _release(request, name, body.draft)
        waiting = release.state == "working"
        if waiting:
            found = templates.Preview()
        else:
            with refusals():
                tracker, found = drafts_of(request).preview_nfo(
                    release, body.text, body.template, body.prompts
                )
    return {
        "tracker": tracker,
        "waiting": waiting,
        "output": found.output,
        "error": found.error,
        "line": found.line,
        "unknown": found.unknown,
        "prompts": found.prompts,
    }
