from collections.abc import Mapping
from types import MappingProxyType
from typing import override

from nfoforge.enums import CaseInsensitiveEnum


class TrackerSelection(CaseInsensitiveEnum):
    TORRENT_LEECH = "TorrentLeech"
    BEYOND_HD = "BeyondHD"
    PASS_THE_POPCORN = "PassThePopcorn"  # noqa: S105 - tracker name, not a credential
    REELFLIX = "ReelFliX"
    AITHER = "Aither"
    HUNO = "HUNO"
    LST = "LST"
    DARK_PEERS = "DarkPeers"
    SHARE_ISLAND = "ShareIsland"
    UPLOAD_CX = "UploadCX"
    ONLY_ENCODES = "OnlyEncodes"
    HDB = "HDBits"
    BLUTOPIA = "Blutopia"
    SEEDPOOL = "SeedPool"
    UTOPIA = "UTP"
    YU_SCENE = "Yu-scene"
    FEAR_NO_PEER = "FearNoPeer"
    SPEEDAPP = "SpeedApp"
    ANTHELION = "Anthelion"

    @override
    def __str__(self) -> str:
        return self.value

    def get_root_url(self) -> str:
        """Return the root URL for each tracker."""
        return TRACKER_ROOT_URLS[self]

    @property
    def short_name(self) -> str:
        """The tracker's short code, e.g. "TL", as typed on the command line."""
        return TRACKER_SHORT_NAMES[self][0]

    @property
    def short_names(self) -> tuple[str, ...]:
        """Every short code the tracker answers to, the usual one first."""
        return TRACKER_SHORT_NAMES[self]


# the codes trackers go by in release tooling; the first is the one shown
TRACKER_SHORT_NAMES: Mapping[TrackerSelection, tuple[str, ...]] = MappingProxyType(
    {
        TrackerSelection.TORRENT_LEECH: ("TL",),
        TrackerSelection.BEYOND_HD: ("BHD",),
        TrackerSelection.PASS_THE_POPCORN: ("PTP",),
        TrackerSelection.REELFLIX: ("RFX", "RF"),
        TrackerSelection.AITHER: ("ATH",),
        TrackerSelection.HUNO: ("HUNO",),
        TrackerSelection.LST: ("LST",),
        TrackerSelection.DARK_PEERS: ("DP",),
        TrackerSelection.SHARE_ISLAND: ("SHRI",),
        TrackerSelection.UPLOAD_CX: ("ULCX",),
        TrackerSelection.ONLY_ENCODES: ("OE",),
        TrackerSelection.HDB: ("HDB",),
        TrackerSelection.BLUTOPIA: ("BLU",),
        TrackerSelection.SEEDPOOL: ("SP",),
        TrackerSelection.UTOPIA: ("UTP",),
        TrackerSelection.YU_SCENE: ("YUS",),
        TrackerSelection.FEAR_NO_PEER: ("FNP",),
        TrackerSelection.SPEEDAPP: ("SPD",),
        TrackerSelection.ANTHELION: ("ANT",),
    }
)


# immutable mapping from tracker selection to its root URL.
TRACKER_ROOT_URLS: Mapping[TrackerSelection, str] = MappingProxyType(
    {
        TrackerSelection.TORRENT_LEECH: "https://www.torrentleech.org/",
        TrackerSelection.BEYOND_HD: "https://beyond-hd.me/",
        TrackerSelection.PASS_THE_POPCORN: "https://passthepopcorn.me/",
        TrackerSelection.REELFLIX: "https://reelflix.cc/",
        TrackerSelection.AITHER: "https://aither.cc/",
        TrackerSelection.HUNO: "https://hawke.uno/",
        TrackerSelection.LST: "https://lst.gg/",
        TrackerSelection.DARK_PEERS: "https://darkpeers.org/",
        TrackerSelection.SHARE_ISLAND: "https://shareisland.org/",
        TrackerSelection.UPLOAD_CX: "https://upload.cx/",
        TrackerSelection.ONLY_ENCODES: "https://onlyencodes.cc/",
        TrackerSelection.HDB: "https://hdbits.org/",
        TrackerSelection.BLUTOPIA: "https://blutopia.cc/",
        TrackerSelection.SEEDPOOL: "https://seedpool.org/",
        TrackerSelection.UTOPIA: "https://utp.to/",
        TrackerSelection.YU_SCENE: "https://yu-scene.net/",
        TrackerSelection.FEAR_NO_PEER: "https://fearnopeer.com/",
        TrackerSelection.SPEEDAPP: "https://speedapp.io/",
        TrackerSelection.ANTHELION: "https://anthelion.me/",
    }
)
