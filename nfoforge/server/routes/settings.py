"""Editing a profile from the browser: its settings as a form, and saving
changes (`nfoforge.core.profile_settings`). Credentials are write-only.

Unlike the read-only routes, these work on a profile that does not load: fixing
one is part of what an editor is for. When it does load, the plugin settings
are a pick of its plugins rather than their ids as text.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from nfoforge.backend.send_release import SendError, try_folder
from nfoforge.backend.torrent_clients.trial import try_client
from nfoforge.backend.utils.arr_client import LibraryError, library_at
from nfoforge.cli.app import CliError, require_data_folder_ready
from nfoforge.config.config import ConfigManager
from nfoforge.config.operations import LIBRARIES
from nfoforge.config.paths import default_paths
from nfoforge.core.listings import plugin_choices
from nfoforge.core.profile_files import (
    ProfileFileError,
    create_profile,
    delete_profile,
)
from nfoforge.core.profile_settings import (
    SettingsConflict,
    SettingsError,
    SettingsForm,
    draft_settings,
    offer_plugins,
    offer_presets,
    offer_templates,
    offer_tools,
    read_appearance,
    read_form,
    save_appearance,
    save_changes,
    save_preset,
    save_release_note,
)
from nfoforge.core.templates import template_names
from nfoforge.core.workflow.draft import DraftError
from nfoforge.enums.torrent_client import QBittorrentAuthMode, TorrentClientSelection
from nfoforge.payloads.clients import (
    QBittorrentConfig,
    RTorrentConfig,
    TorrentClient,
    TransmissionConfig,
)
from nfoforge.server.notify import Notice, NoticeKind, WebhookProblem, deliver
from nfoforge.server.profiles import ProfileNotFound, Profiles, ProfileUnavailable

router = APIRouter(prefix="/api")


class SettingsChanges(BaseModel):
    version: str
    """The `version` the form was read at."""
    changes: dict[str, Any]
    """Dotted setting path -> new value; settings left out stay as they are."""


def _profile_path(request: Request, name: str):
    profiles: Profiles = request.app.state.profiles
    try:
        require_data_folder_ready()
    except CliError as error:
        raise HTTPException(409, str(error)) from None
    if name not in profiles.names():
        raise HTTPException(404, f"No profile named {name!r}")
    return default_paths().user_configs / f"{name}.toml"


def _validator(request: Request) -> ConfigManager:
    # built from the packaged default, which does not change while serving
    state = request.app.state
    if getattr(state, "settings_validator", None) is None:
        state.settings_validator = ConfigManager.validator()
    return state.settings_validator


def _as_dict(request: Request, name: str, form: SettingsForm) -> dict[str, Any]:
    profiles: Profiles = request.app.state.profiles
    try:
        config = profiles.load(name)
        choices = plugin_choices(config)
        offer_presets(form, sorted(config.settings.presets))
        offer_tools(form, config.settings.dependencies)
    except (ProfileNotFound, ProfileUnavailable):
        choices = None
    if choices is not None:
        offer_plugins(form, choices)
    offer_templates(form, template_names())
    return form.as_dict()


class NewProfile(BaseModel):
    name: str
    copy_of: str | None = None
    """The profile to take every setting from; NfoForge's own without one."""


@router.post("/profiles")
def create(request: Request, body: NewProfile) -> dict[str, str]:
    if body.copy_of is not None:
        _profile_path(request, body.copy_of)
    try:
        require_data_folder_ready()
        return {"name": create_profile(body.name, body.copy_of)}
    except CliError as error:
        raise HTTPException(409, str(error)) from None
    except ProfileFileError as error:
        raise HTTPException(422, str(error)) from None


@router.delete("/profiles/{name}")
def delete(request: Request, name: str) -> dict[str, str]:
    """Take a profile out of use. Its file is kept, and so are its releases."""
    _profile_path(request, name)
    try:
        request.app.state.drafts.leave(name)
        return {"kept": str(delete_profile(name))}
    except (DraftError, ProfileFileError) as error:
        raise HTTPException(409, str(error)) from None


@router.get("/profiles/{name}/settings")
def settings(request: Request, name: str) -> dict[str, Any]:
    path = _profile_path(request, name)
    try:
        form = read_form(name, path, _validator(request))
    except SettingsError as error:
        raise HTTPException(409, str(error)) from None
    return _as_dict(request, name, form)


Choice = Annotated[str, StringConstraints(pattern=r"^[a-z]{1,20}$")]


class Appearance(BaseModel):
    """The whole look. The choices are the page's (`appearance.svelte.ts`)."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["light", "dark", "system"]
    palette: Choice
    density: Choice
    corners: Choice
    accent: Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] | None
    """None for the palette's own."""
    black: bool


@router.get("/profiles/{name}/appearance")
def appearance(request: Request, name: str) -> dict[str, Any]:
    """How the page looks with this profile; null when nothing was chosen."""
    path = _profile_path(request, name)
    try:
        return {"look": read_appearance(path)}
    except SettingsError as error:
        raise HTTPException(409, str(error)) from None


@router.put("/profiles/{name}/appearance")
def put_appearance(request: Request, name: str, body: Appearance) -> dict[str, Any]:
    path = _profile_path(request, name)
    try:
        save_appearance(path, body.model_dump())
    except SettingsError as error:
        raise HTTPException(409, str(error)) from None
    return {"look": body.model_dump()}


class ReleaseNote(BaseModel):
    text: str


def _keep_note(
    request: Request, name: str, note: str, text: str | None
) -> dict[str, Any]:
    path = _profile_path(request, name)
    try:
        save_release_note(path, note, text, _validator(request))
        profiles: Profiles = request.app.state.profiles
        return {"notes": dict(profiles.load(name).settings.release_notes.notes)}
    except SettingsError as error:
        raise HTTPException(422, str(error)) from None
    except ProfileUnavailable as error:
        raise HTTPException(409, str(error)) from None


@router.put("/profiles/{name}/release-notes/{note:path}")
def save_note(
    request: Request, name: str, note: str, body: ReleaseNote
) -> dict[str, Any]:
    """Keep a release note for reuse. Returns every note kept."""
    return _keep_note(request, name, note, body.text)


@router.delete("/profiles/{name}/release-notes/{note:path}")
def delete_note(request: Request, name: str, note: str) -> dict[str, Any]:
    return _keep_note(request, name, note, None)


@router.post("/profiles/{name}/webhook/test")
def test_webhook(request: Request, name: str) -> dict[str, bool]:
    """Send a test message to the webhook the profile is saved with."""
    profiles: Profiles = request.app.state.profiles
    try:
        url = profiles.load(name).settings.general.webhook_url
    except ProfileNotFound:
        raise HTTPException(404, f"No profile named {name!r}") from None
    except ProfileUnavailable as error:
        raise HTTPException(409, str(error)) from None
    if not url:
        raise HTTPException(409, "There is no webhook to test. Save one first")
    try:
        deliver(
            url,
            Notice(
                NoticeKind.TEST, "NfoForge", "Notifications arrive here.", profile=name
            ),
        )
    except WebhookProblem as error:
        raise HTTPException(502, str(error)) from None
    return {"sent": True}


class SendFolder(BaseModel):
    folder: str
    """As typed, saved or not."""


@router.post("/profiles/{name}/send-folder/test")
def test_send_folder(request: Request, name: str, body: SendFolder) -> dict[str, str]:
    """Look for the folder releases are sent to. rclone is the one the profile is
    saved with: a program that is only typed is not run."""
    try:
        settings = request.app.state.profiles.load(name).settings
    except ProfileNotFound:
        raise HTTPException(404, f"No profile named {name!r}") from None
    except ProfileUnavailable as error:
        raise HTTPException(409, str(error)) from None
    try:
        return {"found": try_folder(body.folder, settings.dependencies.rclone)}
    except SendError as error:
        raise HTTPException(502, str(error)) from None


class LibraryAddress(BaseModel):
    """As typed. A blank key is the one that `id` is saved with, for the
    address it is saved with: it is sent nowhere else."""

    app: str
    url: str
    api_key: str = ""
    id: str = ""


@router.post("/profiles/{name}/libraries/test")
def test_library(request: Request, name: str, body: LibraryAddress) -> dict[str, str]:
    """Ask a Radarr, Sonarr or Scryer who it is."""
    if body.app not in LIBRARIES:
        raise HTTPException(404, f"No library named {body.app!r}")
    try:
        settings = request.app.state.profiles.load(name).settings
    except ProfileNotFound:
        raise HTTPException(404, f"No profile named {name!r}") from None
    except ProfileUnavailable as error:
        raise HTTPException(409, str(error)) from None
    url, key = body.url.strip(), body.api_key.strip()
    if not key and body.id:
        saved = next((x for x in settings.libraries if x.instance_id == body.id), None)
        if saved is not None and (saved.app, saved.base_url) == (body.app, url):
            key = saved.api_key
    if not url or not key:
        raise HTTPException(409, "Enter its address and API key first")
    try:
        return {"found": library_at(body.app, url, key).test(settings.general.timeout)}
    except LibraryError as error:
        raise HTTPException(502, str(error)) from None


class ClientChanges(BaseModel):
    changes: dict[str, Any] = {}
    """What is not saved yet, as a save would send it."""


def _secret_used(config: TorrentClient) -> tuple[str, str]:
    """What the client is logged in to with: its setting, and what it holds.
    Nothing when that is part of the address."""
    if isinstance(config, (RTorrentConfig, TransmissionConfig)):
        return "", ""
    if (
        isinstance(config, QBittorrentConfig)
        and config.auth_mode is QBittorrentAuthMode.API_KEY
    ):
        return "specific_params.api_key", config.api_key
    return "password", config.password or ""


@router.post("/profiles/{name}/clients/{client}/test")
def test_client(
    request: Request, name: str, client: str, body: ClientChanges
) -> dict[str, str]:
    """Log in to a torrent client with what is on the form, saved or not.

    A saved password or key goes only to the address it is saved with.
    """
    path = _profile_path(request, name)
    try:
        selection = TorrentClientSelection[client.upper()]
    except KeyError:
        raise HTTPException(404, f"No torrent client named {client!r}") from None
    table = f"torrent_client.{client.lower()}."
    changes = {k: v for k, v in body.changes.items() if k.startswith(table)}
    try:
        saved = draft_settings(name, path, {}).torrent_clients.by_selection()[selection]
        settings = draft_settings(name, path, changes)
    except SettingsError as error:
        raise HTTPException(422, str(error)) from None
    config = settings.torrent_clients.by_selection()[selection]
    if not isinstance(config, TorrentClient) or not isinstance(saved, TorrentClient):
        raise HTTPException(404, f"No torrent client named {client!r}")
    moved = (config.host, config.port) != (saved.host, saved.port)
    setting, secret = _secret_used(config)
    if moved and secret and not changes.get(table + setting):
        raise HTTPException(
            409,
            "The address is not the saved one. Enter the password or API key "
            "again to test it, or save first",
        )
    worked, message = try_client(config, settings.general.timeout)
    if not worked:
        raise HTTPException(502, message)
    return {"found": message}


class PresetValues(BaseModel):
    """`config.presets.RunPreset`; what is null or empty is left to the
    profile."""

    model_config = ConfigDict(extra="forbid")

    trackers: list[str] | None = None
    image_host: str | None = None
    screenshot_count: int | None = None
    no_screenshots: bool | None = None
    review_screenshots: bool | None = None
    rename: bool | None = None
    filename_token: str | None = None
    mode: str | None = None
    skip_dupe_check: bool | None = None
    review: bool | None = None
    no_inject: bool | None = None
    token_overrides: dict[str, str] | None = None
    prompt_tokens: dict[str, str] | None = None
    plugin_options: dict[str, str] | None = None


class PresetBody(BaseModel):
    values: PresetValues
    was: str | None = None
    """The name it had, for one that is changed."""
    replace: bool = False
    """Take the place of another with this name."""


def _change_preset(request: Request, name: str, preset: str, **change: Any) -> None:
    path = _profile_path(request, name)
    try:
        save_preset(path, preset, validator=_validator(request), **change)
    except SettingsError as error:
        raise HTTPException(422, str(error)) from None


@router.put("/profiles/{name}/presets/{preset:path}")
def put_preset(
    request: Request, name: str, preset: str, body: PresetBody
) -> dict[str, str]:
    values = body.values.model_dump()
    _change_preset(
        request, name, preset, values=values, was=body.was, replace=body.replace
    )
    return {"name": " ".join(preset.split())}


@router.delete("/profiles/{name}/presets/{preset:path}")
def delete_preset(request: Request, name: str, preset: str) -> dict[str, str]:
    _change_preset(request, name, preset, values=None)
    return {"deleted": preset}


@router.put("/profiles/{name}/settings")
def save(request: Request, name: str, body: SettingsChanges) -> dict[str, Any]:
    path = _profile_path(request, name)
    try:
        outcome = save_changes(
            name, path, body.version, body.changes, _validator(request)
        )
    except SettingsConflict as error:
        raise HTTPException(409, str(error)) from None
    except SettingsError as error:
        raise HTTPException(422, str(error)) from None
    return {
        **_as_dict(request, name, outcome.form),
        "changed": outcome.changed,
        "backup": str(outcome.backup) if outcome.backup else None,
    }
