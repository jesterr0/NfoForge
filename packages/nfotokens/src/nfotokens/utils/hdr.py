"""What MediaInfo says of a video's HDR, Dolby Vision's layers above all.

The type of the enhancement layer (FEL or MEL), the CM version and the targets
come from the RPU, which MediaInfo reads since 26.12. An older report, such as
one a saved job holds, leaves them blank.
"""

import re

from pymediainfo import Track

FIELDS = (
    "hdr_format",
    "hdr_format_settings",
    "hdr_format_compatibility",
)


def dolby_vision(track: Track) -> dict[str, str]:
    """Its `layers` (BL+FEL+RPU), what plays the base layer (`base`), and its
    `profile` (7.6, 8.1, 5); empty for a video without Dolby Vision."""
    formats, layers, bases = (
        str(getattr(track, field) or "").split(" / ") for field in FIELDS
    )
    at = next((i for i, f in enumerate(formats) if f.startswith("Dolby Vision")), None)
    if at is None:
        return {}
    base = bases[at] if at < len(bases) else ""
    text = str((track.other_hdr_format or [""])[0])
    # "Profile 7.6, dvhe.07.06"; without the first, the second's profile
    profile = re.search(r"Profile (\d+(?:\.\d+)?)", text) or re.search(
        r"dv\w\w\.0?(\d+)", str(track.hdr_format_profile or text)
    )
    return {
        "layers": layers[at] if at < len(layers) else "",
        # profile 7's is the HDR10 of a UHD Blu-ray, and MediaInfo names the disc
        "base": "HDR10" if base == "Blu-ray" else base,
        "profile": profile[1] if profile else "",
    }


def enhancement_layer(track: Track) -> str:
    """FEL or MEL; blank where there is none, or MediaInfo does not know which."""
    found = {"FEL", "MEL"} & set(dolby_vision(track).get("layers", "").split("+"))
    return found.pop() if found else ""


def light_level(track: Track, name: str) -> str:
    """`cll` or `fall` in cd/m2; from Dolby Vision's metadata if nowhere else."""
    field = {
        "cll": "maximum_content_light_level",
        "fall": "maximum_frameaverage_light_level",
    }[name]
    value = getattr(track, field) or getattr(track, f"max{name}__level_6")
    # 1015 now, "1 015 cd/m2" before 26.12
    number = re.match(r"\d+", str(value or "").replace(" ", ""))
    return number[0] if number else ""
