"""Links that stand in for screenshots that are not uploaded yet.

A review shows the NFOs before anything leaves the machine, so they are
rendered with these instead of an image host's links. Each names its image's
position in the run's sorted screenshots, which is what the uploaded links are
filed by, so an NFO edited during the review gets the real links put in where
the stand-ins were.
"""

from __future__ import annotations

from collections.abc import Mapping
import re

from nfoforge.packages.custom_types import ImageUploadData

STAND_IN_HOST = "nfoforge.invalid"
"""`.invalid` is reserved (RFC 2606): it can never be a real site."""

_STAND_IN = re.compile(rf"https://{re.escape(STAND_IN_HOST)}/(\d+)(\.thumb)?\.png")


def stand_in_image(position: int) -> ImageUploadData:
    base = f"https://{STAND_IN_HOST}/{position + 1}"
    return ImageUploadData(f"{base}.png", f"{base}.thumb.png")


def fill_stand_ins(text: str, images: Mapping[int, ImageUploadData]) -> str:
    """`text` with each stand-in replaced by its uploaded image's link.

    Raises `ValueError` when one is left over: its image was not uploaded, or
    the link was changed by hand. An NFO must never be published with one.
    """

    def real(match: re.Match[str]) -> str:
        image = images.get(int(match.group(1)) - 1)
        if image is None or not image.url:
            return match.group(0)
        return (image.medium_url or image.url) if match.group(2) else image.url

    filled = _STAND_IN.sub(real, text)
    if STAND_IN_HOST in filled:
        raise ValueError(
            f"it still has a placeholder screenshot link ({STAND_IN_HOST}) with no "
            "uploaded screenshot to put there"
        )
    return filled
