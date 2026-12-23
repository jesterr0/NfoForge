"""The profiles the web UI reads, loaded once and again when the file changes.

Loaded the way the command line loads them (`nfoforge.cli.app.load_config`):
read-only, with their plugins, refusing a data folder that still needs
`nfoforge setup`. Read-only matters here too: `config edit`
may have the same profile open, and nothing locks the file.
"""

from __future__ import annotations

import threading

from nfoforge.cli.app import CliError, available_profiles, load_config
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.logger.nfo_forge_logger import LOG


class ProfileNotFound(LookupError):
    pass


class ProfileUnavailable(Exception):
    """The profile exists but does not load; the message says why."""


class Profiles:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded: dict[str, tuple[int, ConfigManager]] = {}

    def names(self) -> list[str]:
        return available_profiles()

    def load(self, name: str) -> ConfigManager:
        if name not in self.names():
            raise ProfileNotFound(name)
        path = default_paths().user_configs / f"{name}.toml"
        try:
            stamp = path.stat().st_mtime_ns
        except OSError as error:
            raise ProfileNotFound(name) from error
        with self._lock:
            cached = self._loaded.get(name)
            if cached and cached[0] == stamp:
                return cached[1]
            try:
                config = load_config(name)
            except CliError as error:
                self._loaded.pop(name, None)
                raise ProfileUnavailable(str(error)) from error
            self._loaded[name] = (stamp, config)
            self._set_log_level()
            return config

    def _set_log_level(self) -> None:
        """All profiles write to one log, so the one that wants the most
        detail decides."""
        names = self.names()
        levels = [
            config.settings.general.log_level
            for name, (_, config) in self._loaded.items()
            if name in names
        ]
        if levels:
            LOG.set_log_level(min(levels, key=lambda level: level.value))
