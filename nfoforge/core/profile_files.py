"""Making, copying and deleting profiles: each is a file in the data folder."""

from __future__ import annotations

from pathlib import Path

import tomlkit
from tomlkit.exceptions import ParseError

from nfoforge.config.codec import TomlConfigCodec
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.config.persistence import atomic_write_text, once_free
from nfoforge.core.templates import is_file_name


class ProfileFileError(Exception):
    """It could not be made or deleted; the message says why."""


def _path(name: str) -> Path:
    return default_paths().user_configs / f"{name}.toml"


def _listed() -> dict[str, Path]:
    return {path.stem: path for path in default_paths().user_configs.glob("*.toml")}


def create_profile(name: str, copy_of: str | None = None) -> str:
    """Make a profile with the settings NfoForge comes with, or with those of
    `copy_of`, credentials included. Returns its name.

    A copy does not take over the folder new releases come from: two profiles
    that watch one would each start a draft of the same release.
    """
    name = name.strip()
    if not is_file_name(name):
        raise ProfileFileError(
            "A profile's name is a file name: it can't be blank, start or end "
            'with a dot, or have any of < > : " / \\ | ? *'
        )
    # also when only the case differs, on a disk where that is the same file
    if _path(name).exists():
        raise ProfileFileError(f"There is already a profile named {name!r}")
    source = default_paths().default_config
    if copy_of is not None:
        found = _listed().get(copy_of)
        if found is None:
            raise ProfileFileError(f"No profile named {copy_of!r}")
        source = found
    try:
        text = source.read_text(encoding="utf-8")
        document = tomlkit.parse(text)
        general = document.get("general")
        if (
            copy_of is not None
            and general is not None
            and general.get("release_folder")
        ):
            general["release_folder"] = ""
            text = TomlConfigCodec.dumps(document)
        atomic_write_text(_path(name), text)
    except (OSError, UnicodeError, ParseError) as error:
        raise ProfileFileError(f"Could not make {name!r}: {error}") from error
    return name


def delete_profile(name: str) -> Path:
    """Take a profile out of use. Its file is moved to `old_configs`; returns
    where it is now. The last one stays."""
    listed = _listed()
    path = listed.get(name)
    if path is None:
        raise ProfileFileError(f"No profile named {name!r}")
    if len(listed) == 1:
        raise ProfileFileError("This is the only profile. Make another one first")
    kept = ConfigManager.backup_path(path)
    try:
        once_free(lambda: path.rename(kept))
    except OSError as error:
        raise ProfileFileError(f"Could not delete {path}: {error}") from error
    return kept
