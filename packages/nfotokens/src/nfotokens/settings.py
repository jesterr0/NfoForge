"""Settings a program keeps for its users and hands to the engine."""

from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypedDict, overload

type ResolutionKey = Literal["720p", "1080p", "2160p"]
type HdrType = Literal[
    "SDR",
    "PQ",
    "HLG",
    "HDR10",
    "HDR10+",
    "DV",
    "DV HDR10",
    "DV HDR10+",
]


class DynamicRangeSettingsData(TypedDict):
    resolutions: dict[ResolutionKey, bool]
    hdr_types: dict[HdrType, bool]
    custom_strings: dict[HdrType, str]


class FlatFilter(Protocol):
    def __call__(self, value: str, *args: Any) -> str: ...


@dataclass(slots=True)
class ClaimSwitches:
    """Which claims are read out of the input filename.

    A claim is parsed if and only if `enabled` and its own switch are both
    true. All seven are claims MediaInfo cannot verify; quality/source and
    streaming service are always parsed and have no switch.
    """

    enabled: bool = True
    edition: bool = True
    frame_size: bool = True
    localization: bool = True
    re_release: bool = True
    remux: bool = True
    hybrid: bool = True
    release_group: bool = True


@dataclass(slots=True)
class DynamicRangeSettings:
    resolutions: dict[ResolutionKey, bool]
    hdr_types: dict[HdrType, bool]
    custom_strings: dict[HdrType, str]

    def to_dict(
        self,
    ) -> DynamicRangeSettingsData:
        return {
            "resolutions": dict[ResolutionKey, bool](self.resolutions),
            "hdr_types": dict[HdrType, bool](self.hdr_types),
            "custom_strings": dict[HdrType, str](self.custom_strings),
        }

    @overload
    def __getitem__(self, key: Literal["resolutions"]) -> dict[ResolutionKey, bool]: ...

    @overload
    def __getitem__(self, key: Literal["hdr_types"]) -> dict[HdrType, bool]: ...

    @overload
    def __getitem__(self, key: Literal["custom_strings"]) -> dict[HdrType, str]: ...

    @overload
    def __getitem__(
        self, key: str
    ) -> dict[ResolutionKey, bool] | dict[HdrType, bool] | dict[HdrType, str]: ...

    def __getitem__(
        self, key: str
    ) -> dict[ResolutionKey, bool] | dict[HdrType, bool] | dict[HdrType, str]:
        if key == "resolutions":
            return self.resolutions
        if key == "hdr_types":
            return self.hdr_types
        if key == "custom_strings":
            return self.custom_strings
        raise KeyError(key)

    @overload
    def get(
        self, key: Literal["resolutions"], default: None = None
    ) -> dict[ResolutionKey, bool] | None: ...

    @overload
    def get(
        self, key: Literal["resolutions"], default: dict[ResolutionKey, bool]
    ) -> dict[ResolutionKey, bool]: ...

    @overload
    def get(
        self, key: Literal["hdr_types"], default: None = None
    ) -> dict[HdrType, bool] | None: ...

    @overload
    def get(
        self, key: Literal["hdr_types"], default: dict[HdrType, bool]
    ) -> dict[HdrType, bool]: ...

    @overload
    def get(
        self, key: Literal["custom_strings"], default: None = None
    ) -> dict[HdrType, str] | None: ...

    @overload
    def get(
        self, key: Literal["custom_strings"], default: dict[HdrType, str]
    ) -> dict[HdrType, str]: ...

    @overload
    def get(
        self,
        key: str,
        default: dict[ResolutionKey, bool]
        | dict[HdrType, bool]
        | dict[HdrType, str]
        | None = None,
    ) -> (
        dict[ResolutionKey, bool] | dict[HdrType, bool] | dict[HdrType, str] | None
    ): ...

    def get(
        self,
        key: str,
        default: dict[ResolutionKey, bool]
        | dict[HdrType, bool]
        | dict[HdrType, str]
        | None = None,
    ) -> dict[ResolutionKey, bool] | dict[HdrType, bool] | dict[HdrType, str] | None:
        try:
            return self[key]
        except KeyError:
            return default
