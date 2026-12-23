"""HDR and Dolby Vision tokens, on what MediaInfo 26.12 reports for real files."""

from collections.abc import Callable
from pathlib import Path

from pymediainfo import MediaInfo
import pytest

from nfotokens import open_release

FEL = {
    "HDR_format": "Dolby Vision / SMPTE ST 2086",
    "Other_HDR_format": "Dolby Vision, Version 1.0, Profile 7.6, dvhe.07.06, BL+FEL+RPU, no metadata compression, Blu-ray compatible / SMPTE ST 2086, HDR10 compatible",
    "HDR_Format_Profile": "dvhe.07 / ",
    "HDR_Format_Settings": "BL+FEL+RPU / ",
    "HDR_Format_Compatibility": "Blu-ray / HDR10",
    "CM_version": "2.9",
    "CM_29_targets": "100-nit / 600-nit / 1000-nit",
    "Mastering_display_luminance": "min: 0.0001 cd/m2, max: 1000 cd/m2",
    "Mastering_display_color_primaries": "BT.2020",
    "Maximum_Content_Light_Level": "1015",
    "Maximum_FrameAverage_Light_Level": "214",
}
PROFILE_8 = {
    "HDR_format": "Dolby Vision / SMPTE ST 2094 App 4",
    "Other_HDR_format": "Dolby Vision, Version 1.0, Profile 8.1, dvhe.08.06, BL+RPU, no metadata compression, HDR10 compatible / SMPTE ST 2094 App 4, Version 1, HDR10+ Profile B compatible",
    "HDR_Format_Settings": "BL+RPU / ",
    "HDR_Format_Compatibility": "HDR10 / HDR10+ Profile B",
    "CM_version": "4.0",
    "CM_29_targets": "100-nit",
    "CM_40_targets": "100-nit / 600-nit",
    "MaxCLL__Level_6": "1009",
    "MaxFALL__Level_6": "92",
}
PROFILE_5 = {
    "HDR_format": "Dolby Vision",
    "Other_HDR_format": "Dolby Vision, Version 1.0, dvhe.05.06, BL+RPU",
    "HDR_Format_Profile": "dvhe.05",
    "HDR_Format_Settings": "BL+RPU",
}
# as 24.12 had it, which is what a job saved then holds
BEFORE = {
    "HDR_format": "SMPTE ST 2086",
    "Other_HDR_format": "SMPTE ST 2086, Version HDR10, HDR10 compatible",
    "HDR_Format_Compatibility": "HDR10",
    "Maximum_Content_Light_Level": "1 015 cd/m2",
}


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        (FEL, "7.6|BL+FEL+RPU|HDR10|FEL|2.9"),
        (
            FEL | {"HDR_Format_Settings": "BL+MEL+RPU / "},
            "7.6|BL+MEL+RPU|HDR10|MEL|2.9",
        ),
        (FEL | {"HDR_Format_Settings": "BL+EL+RPU / "}, "7.6|BL+EL+RPU|HDR10||2.9"),
        (PROFILE_8, "8.1|BL+RPU|HDR10||4.0"),
        (PROFILE_5, "5|BL+RPU|||"),
        (BEFORE, "||||"),
        ({}, "||||"),
    ],
)
def test_dolby_vision(
    make: Callable[..., Path], fields: dict[str, str], expected: str
) -> None:
    assert _render(make, fields, FILE_TOKENS) == expected


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        (
            FEL,
            "100-nit / 600-nit / 1000-nit|1015|214|min: 0.0001 cd/m2, max: 1000 cd/m2|BT.2020",
        ),
        (PROFILE_8, "100-nit / 600-nit|1009|92||"),
        (BEFORE, "|1015|||"),
    ],
)
def test_light(
    make: Callable[..., Path], fields: dict[str, str], expected: str
) -> None:
    assert _render(make, fields, NFO_TOKENS) == expected


def test_the_library_is_the_one_that_reads_the_rpu() -> None:
    version = MediaInfo._get_library()[2]  # pyright: ignore[reportPrivateUsage]
    assert tuple(int(part) for part in version.split(".")[:2]) >= (26, 12)


FILE_TOKENS = (
    "dv_profile",
    "dv_layers",
    "dv_base_layer",
    "dv_enhancement_layer",
    "dv_cm_version",
)
NFO_TOKENS = (
    "dv_target_displays",
    "max_cll",
    "max_fall",
    "mastering_display_luminance",
    "mastering_display_primaries",
)


def _render(
    make: Callable[..., Path], fields: dict[str, str], tokens: tuple[str, ...]
) -> str:
    release = open_release(make("The.Movie.2024.2160p.UHD.BluRay.HEVC-SRC.mkv"))
    text = "".join(
        f"<{name.removeprefix('Other_')}>{value}</{name.removeprefix('Other_')}>"
        for name, value in sorted(fields.items())
    )
    report = MediaInfo(
        f'<Mediainfo><File><track type="Video">{text}</track></File></Mediainfo>'
    )
    media = release.media
    media.file_list_mediainfo = dict.fromkeys(media.file_list_mediainfo, report)
    return release.render("|".join(f"{{{{ {token} }}}}" for token in tokens)).strip()
