"""Asking a torrent client whether it answers with the settings given."""

from __future__ import annotations

from nfoforge.backend.torrent_clients.deluge import DelugeClient
from nfoforge.backend.torrent_clients.qbittorrent.client import QBittorrentClient
from nfoforge.backend.torrent_clients.rtorrent import RTorrentClient
from nfoforge.backend.torrent_clients.transmission import TransmissionClient
from nfoforge.exceptions import TrackerClientError
from nfoforge.payloads.clients import (
    DelugeConfig,
    NetworkTorrentClientConfig,
    QBittorrentConfig,
    RTorrentConfig,
)
from nfoforge.utils.secret_redaction import scrub_secrets


def try_client(config: NetworkTorrentClientConfig, timeout: int) -> tuple[bool, str]:
    """Log in to the client. Whether it worked, and what to tell the user."""
    try:
        if isinstance(config, QBittorrentConfig):
            worked, message = QBittorrentClient(config, timeout).test()
        elif isinstance(config, DelugeConfig):
            worked, message = DelugeClient(config, timeout).test()
        elif isinstance(config, RTorrentConfig):
            worked, message = RTorrentClient(config, timeout).test()
        else:
            worked, message = TransmissionClient(config, timeout).test()
    except TrackerClientError as error:
        worked, message = False, str(error)
    return worked, scrub_secrets(message)
