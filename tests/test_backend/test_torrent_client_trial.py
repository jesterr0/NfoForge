"""Asking a torrent client whether it answers."""

from unittest.mock import patch
import xmlrpc.client

import pytest

from nfoforge.backend.torrent_clients.trial import try_client
from nfoforge.payloads.clients import (
    DelugeConfig,
    NetworkTorrentClientConfig,
    QBittorrentConfig,
    RTorrentConfig,
    TransmissionConfig,
)

CLIENTS = "nfoforge.backend.torrent_clients"


@pytest.mark.parametrize(
    ("config", "target"),
    [
        (QBittorrentConfig(host="http://x"), "qbittorrent.client.QBittorrentClient"),
        (DelugeConfig(host="http://x", password="p"), "deluge.DelugeClient"),  # noqa: S106 - made up
        (RTorrentConfig(host="http://x"), "rtorrent.RTorrentClient"),
    ],
)
def test_each_client_is_asked(config: NetworkTorrentClientConfig, target: str) -> None:
    with patch(f"{CLIENTS}.{target}.test", return_value=(True, "Yes")):
        assert try_client(config, 5) == (True, "Yes")


def test_transmission_is_asked() -> None:
    with patch(f"{CLIENTS}.transmission.TransmissionClientFromUrl") as connect:
        assert try_client(TransmissionConfig(host="http://x"), 5)[0] is True
    connect.assert_called_once_with(url="http://x", timeout=5)


def test_a_client_that_cannot_be_made_says_why() -> None:
    for config in (
        QBittorrentConfig(),
        DelugeConfig(),
        RTorrentConfig(),
        TransmissionConfig(),
    ):
        worked, message = try_client(config, 5)
        assert not worked
        assert message


def test_a_login_in_the_address_is_not_repeated() -> None:
    refused = xmlrpc.client.ProtocolError(
        "me:hunter2@box.example/RPC2",
        401,
        "Unauthorized",
        {},  # type: ignore[arg-type]
    )
    with patch(f"{CLIENTS}.rtorrent.xmlrpc.client.Server") as server:
        server.return_value.system.client_version.side_effect = refused
        worked, message = try_client(
            RTorrentConfig(host="http://me:hunter2@box.example/RPC2"), 5
        )
    assert not worked
    assert "401" in message
    assert "hunter2" not in message
