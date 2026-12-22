"""A Blu-ray's DDP: an AC-3 core with the rest beside it (issue 214).

What MediaInfo 26.12 says of one, made of a 640 kb/s core and a 640 kb/s
dependent stream: `format` names the core, `other_format` the whole."""

from types import SimpleNamespace
from typing import Any

import pytest

from nfotokens.utils.audio_codecs import AudioCodecs, full_format


@pytest.mark.parametrize(
    ("core", "whole", "written"),
    [
        ("AC-3", "AC-3", "DD"),
        ("AC-3", "E-AC-3", "DDP"),
        ("AC-3", "E-AC-3 JOC", "DDP Atmos"),
        ("AC-3", "AC-3 Dep JOC", "DDP Atmos"),
        ("E-AC-3", "E-AC-3", "DDP"),
        ("E-AC-3", "E-AC-3 JOC", "DDP Atmos"),
    ],
)
def test_the_whole_track_counts(core: str, whole: str, written: str) -> None:
    track: Any = SimpleNamespace(format=core, other_format=[whole])
    assert AudioCodecs().get_codec(track) == written
    assert full_format(track) == whole


def test_a_track_with_one_format() -> None:
    track: Any = SimpleNamespace(format="FLAC", other_format=None)
    assert full_format(track) == "FLAC"
