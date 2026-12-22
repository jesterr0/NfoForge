"""Modules that live in `packages/nfotokens` or `desktop` now, by the names they had.

Plugins import them by the old name, and one that is compiled cannot be changed
to the new. Nothing in NfoForge itself does. The old name gives the very same
module, so its classes are the same ones too.
"""

from collections.abc import Sequence
from importlib import import_module
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import ModuleSpec
import sys
from types import ModuleType
from typing import override

MOVED = {
    "nfoforge.backend.tokens": "nfotokens.tokens",
    "nfoforge.backend.rename_files": "nfotokens.rename_files",
    "nfoforge.nf_jinja2": "nfotokens.nf_jinja2",
    "nfoforge.utils.super_sub": "nfotokens.utils.super_sub",
    "nfoforge.payloads.media_analysis_cache": "nfotokens.media",
    "nfoforge.enums.audio_channels": "nfotokens.enums",
    "nfoforge.backend.utils.anime": "nfotokens.utils.anime",
    "nfoforge.backend.utils.audio_channels": "nfotokens.utils.audio_channels",
    "nfoforge.backend.utils.audio_codecs": "nfotokens.utils.audio_codecs",
    "nfoforge.backend.utils.episode_matching": "nfotokens.utils.episode_matching",
    "nfoforge.backend.utils.filename_claims": "nfotokens.utils.filename_claims",
    "nfoforge.backend.utils.guessit_helpers": "nfotokens.utils.guessit_helpers",
    "nfoforge.backend.utils.language": "nfotokens.utils.language",
    "nfoforge.backend.utils.media_files": "nfotokens.utils.media_files",
    "nfoforge.backend.utils.media_info_utils": "nfotokens.utils.media_info_utils",
    "nfoforge.backend.utils.rename_normalizations": "nfotokens.utils.rename_normalizations",
    "nfoforge.backend.utils.resolution": "nfotokens.utils.resolution",
    "nfoforge.backend.utils.streaming_services": "nfotokens.utils.streaming_services",
    "nfoforge.backend.utils.token_utils": "nfotokens.utils.token_utils",
    "nfoforge.backend.utils.token_validation": "nfotokens.utils.token_validation",
    "nfoforge.backend.utils.tvdb_episodes": "nfotokens.utils.tvdb_episodes",
    "nfoforge.core.disc.bdinfo_report": "nfotokens.disc.bdinfo_report",
    "nfoforge.core.disc.model": "nfotokens.disc.model",
    "nfoforge.core.disc.naming": "nfotokens.disc.naming",
    "nfoforge.core.disc.size": "nfotokens.disc.size",
}


DESKTOP = "nfoforge.frontend"
"""The whole desktop app, now `nfoforge_desktop`; these were beside it."""

MOVED_TO_DESKTOP = {
    "nfoforge.backend.job_queue": "nfoforge_desktop.job_queue",
    "nfoforge.config.data_location": "nfoforge_desktop.data_location",
    "nfoforge.config.profiles": "nfoforge_desktop.profiles",
    "nfoforge.config.transfer": "nfoforge_desktop.transfer",
    "nfoforge.enums.settings_window": "nfoforge_desktop.enums.settings_window",
    "nfoforge.enums.tmdb_languages": "nfoforge_desktop.enums.tmdb_languages",
    "nfoforge.enums.wizard": "nfoforge_desktop.enums.wizard",
    "nfoforge.exceptions.utils": "nfoforge_desktop.exceptions",
    "nfoforge.plugins.plugin_wizard_base": "nfoforge_desktop.plugin_wizard_base",
}


def new_name(name: str) -> str | None:
    if name == DESKTOP or name.startswith(f"{DESKTOP}."):
        return "nfoforge_desktop" + name.removeprefix(DESKTOP)
    return MOVED.get(name) or MOVED_TO_DESKTOP.get(name)


class _Alias(Loader):
    @override
    def exec_module(self, module: ModuleType) -> None:
        # what is imported is whatever `sys.modules` holds when this returns
        moved = new_name(module.__name__)
        assert moved  # noqa: S101 - the finder made this for a name that has one
        sys.modules[module.__name__] = import_module(moved)


class _Finder(MetaPathFinder):
    @override
    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        return ModuleSpec(fullname, _Alias()) if new_name(fullname) else None


def install() -> None:
    if not any(isinstance(finder, _Finder) for finder in sys.meta_path):
        # first, or an old checkout's emptied folders are found under these names
        sys.meta_path.insert(0, _Finder())
