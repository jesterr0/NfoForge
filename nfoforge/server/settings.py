"""Where the server listens and what it serves."""

from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
from pathlib import Path

from nfoforge.backend.utils.working_dir import asset_root

DEFAULT_PORT = 8766
"""Not 8765: the command line's screenshot review page has that one (and
VideoForge, which often runs on the same machine)."""


def web_dist() -> Path:
    """The built web UI (`npm run build` in `web/`), beside `assets/`: in the
    checkout, or in a release's bundle."""
    return asset_root().parent / "web" / "dist"


@dataclass(slots=True)
class ServerSettings:
    data_dir: Path
    """Where `auth.json` is kept: the data folder, beside the profiles."""
    host: str = "127.0.0.1"
    """One user, this machine: the login is optional, so don't listen beyond it
    by default."""
    port: int = DEFAULT_PORT
    frontend_dir: Path = field(default_factory=web_dist)
    allowed_hosts: list[str] = field(default_factory=list)
    """Extra exact hostnames, without ports. An IP address needs no entry."""
    allowed_origins: list[str] = field(default_factory=list)
    """Proxy or dev origins, for when the Host header is rewritten."""

    @property
    def is_loopback(self) -> bool:
        if self.host == "localhost":
            return True
        try:
            return ipaddress.ip_address(self.host).is_loopback
        except ValueError:
            return False
