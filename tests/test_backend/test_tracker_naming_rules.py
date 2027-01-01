"""The hardcoded entries must match the naming rules each tracker publishes.

`test_title_rules.py` and `test_title_render.py` check the machinery: that
an entry is well formed and that composing and normalising one behaves. This
file checks that what the entries *say* is right -- the exact component
order, spelling and separators from each tracker's own wiki -- by rendering
through the real pipeline and reading the finished string.

The rules being pinned, quoted as saved:

- Aither remux .... Title Year REPACK Resolution Source REMUX HDR VideoCodec
                    AudioCodec Channels Metadata-Crew
- Aither encode ... Title Year REPACK Resolution Source AudioCodec Channels
                    Metadata HDR VideoCodec-Crew
- Aither WEB-DL ... Title Year REPACK Resolution Service WEB-DL AudioCodec
                    Channels Metadata HDR VideoCodec-Tag
- LST disc/remux .. ... Resolution ... SOURCE TYPE Hi10P HDR Vcodec Dub
                    Acodec Channels Object - Tag
- LST encode/web .. ... Resolution ... SOURCE TYPE Dub Acodec Channels Object
                    Hi10P HDR Vcodec - Tag
- ReelFliX ........ rule 4: "The elements do not need to be in a specific
                    order, but every required element must be present and
                    clearly readable", with a blank tag preferred over a
                    NOGROUP placeholder. Composes no layout: the user's
                    global template supplies the elements, and the
                    published spellings reach it through normalisation --
                    see `test_reelflix_imposes_its_spellings_on_the_user_template`
- BeyondHD ........ remux/encode/web-dl with no tag must end "-NOGROUP";
                    an optical source leads its resolution ("BluRay 1080p"),
                    while web keeps "2160p AMZN WEB-DL"; frame size, cut and
                    localization are stated in that order ahead of the source
                    ("IMAX Directors Cut Subbed REPACK UHD BluRay 2160p")

Known gaps, deliberately not asserted because NfoForge has no token for them.
Each needs a new token rather than an edit to an entry:

- Full discs. Aither's Country and LST's Region, plus their disc-specific
  source spellings ("Blu-ray", "NTSC DVD9", "3xDVD9") where `{source}` renders
  "BluRay"/"DVD". Full-disc uploads are not supported yet, so this stays out.
- Spoken-language components: FRENCH/JAPANESE and ZXX. Dual-Audio and Dubbed
  are *not* gaps -- `{audio_language_dual}` and `{localization}` cover them,
  and the Dub component composes the pair on Aither and LST.
- LST-only: Hi10P, 3D and RERip. "PQ10" is no longer a gap either: the
  dynamic range resolves to an identity and LST's entry spells it, where
  Aither says nothing at all. ReelFliX composes no layout, so its "PQ10"
  is a vocabulary row on the user's global template.
- `{cut}` still renders "Directors Cut" and "Extended Cut" on BeyondHD, whose
  cut rules have not been gathered. It is no longer a gap on the four whose
  have: the normalization table is shared with filename generation, where an
  apostrophe is unwanted, but a vocabulary row reaches the title alone -- see
  `test_the_published_cut_spellings_reach_the_title`.
"""

from collections.abc import Sequence
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import re

import pytest

from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.trackers.title_render import (
    compose_token_string,
    normalise_title,
    render_tracker_title,
    resolve_dynamic_range,
)
from nfoforge.backend.trackers.title_rules import (
    TITLE_RULES,
    Composition,
    ConditionalOrder,
    DynamicRangeRule,
    ReleaseProperties,
)
from nfoforge.backend.utils.example_parsed_movie_data import (
    EXAMPLE_MEDIA_INPUT_PAYLOAD,
    EXAMPLE_SEARCH_PAYLOAD as MOVIE_SEARCH_PAYLOAD,
)
from nfoforge.backend.utils.hdr_identity import resolve_hdr_identity
from nfoforge.config.models import ClaimSwitches
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.token_replacer import ColonReplace, UnfilledTokenRemoval
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.payloads.series import build_series_release_info
from nfotokens.enums import EpisodeFormat
from nfotokens.tokens import FileToken
from nfotokens.utils.filename_claims import detect_filename_claims

# the example is from the current year, the names below are not
EXAMPLE_SEARCH_PAYLOAD = replace(MOVIE_SEARCH_PAYLOAD, year=2026)

# The release shapes the rules distinguish. Only the *name* matters here: it
# drives the filename attributes (REMUX/HYBRID/REPACK) and the source guess,
# while the mediainfo behind it stays the example payload's.
REMUX_NAME = "Movie.Name.2026.REPACK.UHD.BluRay.2160p.TrueHD.Atmos.7.1.DV.HEVC.REMUX-SomeGroup.mkv"
ENCODE_NAME = "Movie.Name.2026.1080p.BluRay.TrueHD.Atmos.7.1.DV.HEVC.x265-SomeGroup.mkv"
WEB_NAME = (
    "Movie.Name.2026.2160p.AMZN.WEB-DL.TrueHD.Atmos.7.1.DV.HEVC.H.265-SomeGroup.mkv"
)
# Carries all three of the components BeyondHD states ahead of its source,
# which the other three trackers order differently and one of which they do
# not state at all.
CLAIMED_NAME = (
    "Movie.Name.2026.IMAX.Directors.Cut.Subbed.REPACK.UHD.BluRay.2160p."
    "TrueHD.Atmos.7.1.DV.HEVC.REMUX-SomeGroup.mkv"
)
# The one cut the four entries disagree about. LST forbids it in a name;
# Aither and ReelFliX allow it, so the same release is named differently on
# each -- which is why the rule lives in LST's entry and not in {cut}.
THEATRICAL_NAME = (
    "Movie.Name.2026.Theatrical.Cut.UHD.BluRay.2160p."
    "TrueHD.Atmos.7.1.DV.HEVC.REMUX-SomeGroup.mkv"
)
# The two cuts every published guide spells differently from NfoForge's own
# normalization table, which filenames and other trackers key on.
DIRECTORS_NAME = (
    "Movie.Name.2026.Directors.Cut.UHD.BluRay.2160p."
    "TrueHD.Atmos.7.1.DV.HEVC.REMUX-SomeGroup.mkv"
)
EXTENDED_NAME = (
    "Movie.Name.2026.Extended.Cut.UHD.BluRay.2160p."
    "TrueHD.Atmos.7.1.DV.HEVC.REMUX-SomeGroup.mkv"
)


def _media(name: str):
    path = Path(name)
    return replace(
        EXAMPLE_MEDIA_INPUT_PAYLOAD,
        input_path=path,
        file_list=[path],
        file_list_mediainfo={
            path: next(iter(EXAMPLE_MEDIA_INPUT_PAYLOAD.file_list_mediainfo.values()))
        },
    )


_CLAIM_KEYS = (
    "edition",
    "frame_size",
    "localization",
    "re_release",
    "remux",
    "hybrid",
    "release_group",
)


def _claim_overrides(name: str) -> dict[str, str]:
    """The switchable claims stage 1 reads from a release name."""
    detected = detect_filename_claims(
        [Path(name).stem],
        ClaimSwitches(
            enabled=True,
            edition=True,
            frame_size=True,
            localization=True,
            re_release=True,
            remux=True,
            hybrid=True,
            release_group=True,
        ),
    ).as_override_tokens()
    return {k: v for k, v in detected.items() if k in _CLAIM_KEYS}


SERIES_TITLE = "Show Name"
EPISODE_TITLE = "Some Episode Title"


def _dynamic_range_rule(composition: Composition) -> DynamicRangeRule:
    """The entry's dynamic range rule, wherever it sits in the composition."""
    for component in composition.components:
        if isinstance(component, DynamicRangeRule):
            return component
        if isinstance(component, ConditionalOrder):
            for branch in (component.then, component.otherwise):
                for inner in branch:
                    if isinstance(inner, DynamicRangeRule):
                        return inner
    raise AssertionError("composition carries no dynamic range rule")


def _series_payloads(
    media, season: int, episodes: tuple[int, ...], episode_name: str
) -> tuple[object, MediaSearchPayload]:
    """Turn the example payload into one of the three series shapes.

    Passing no episodes stands in for a pack here, because `_render` builds
    `ReleaseProperties` directly and a pack resolves to no episodes. It is
    not how the app represents one: `build_series_release_info` reads the
    per-file mappings, so a real pack carries every episode it covers. See
    `test_a_season_pack_is_designated_by_its_season_alone`, which goes
    through that derivation rather than around it.

    A span carries `episode_end`, which is the only definition of a span in
    the token replacer -- so a test cannot accidentally build a span that
    the tokens would not recognise as one.
    """
    path = media.input_path
    episode_map: dict[Path, dict[str, object]] = {}
    if episodes:
        row: dict[str, object] = {
            "season": season,
            "episode": episodes[0],
            "episode_name": episode_name,
            "episode_data": {
                "seasonNumber": season,
                "number": episodes[0],
                "name": episode_name,
            },
        }
        if len(episodes) > 1:
            row["episode_end"] = episodes[-1]
        episode_map[path] = row

    series_media = replace(
        media, media_type=MediaType.SERIES, series_episode_map=episode_map
    )
    search = MediaSearchPayload(
        media_type=MediaType.SERIES,
        title=SERIES_TITLE,
        tvdb_data={
            "episodes": [
                {"seasonNumber": season, "number": number, "name": episode_name}
                for number in episodes
            ]
        },
    )
    return series_media, search


def _render(
    tracker: TrackerSelection,
    name: str,
    source: str | None,
    *,
    release_group: str | None = None,
    streaming_service: str | None = None,
    season: int | None = None,
    episodes: tuple[int, ...] = (),
    episode_name: str = EPISODE_TITLE,
) -> str:
    """Render a tracker's title exactly as generate_tracker_title would.

    Goes through the real pipeline -- compose from the entry, render, then
    normalise -- rather than reaching for a packaged token string, which no
    longer exists.

    Passing a season switches the payload to a series one, so the episode
    tokens are asked the same question the app asks them.

    `source=None` leaves the override out entirely and lets detection answer,
    which is the shape of a run where the user never picked a quality --
    renaming switched off, or a Quality combo that never fired its change
    signal. It is not an edge case: `source` is not a switchable claim, so
    the override is absent unless a user chose one.
    """
    # Stage 3 reads no claim off the filename, so they arrive as overrides --
    # exactly what generate_tracker_title receives from the rename page. The
    # release group is among them now, and an explicit `release_group`
    # argument still wins, which is how a test states a group its fixture
    # name does not carry. Streaming service is deliberately not injected
    # unless a test asks: it is still detected downstream, and an override
    # would bypass the service token's own web-source gating.
    overrides: dict[str, str] = _claim_overrides(name)
    if source is not None:
        overrides["source"] = source
    if release_group is not None:
        overrides["release_group"] = release_group
    if streaming_service is not None:
        overrides["streaming_service"] = streaming_service

    media = _media(name)
    search = EXAMPLE_SEARCH_PAYLOAD
    if season is not None:
        media, search = _series_payloads(media, season, episodes, episode_name)
    media_info = next(iter(media.file_list_mediainfo.values()), None)
    height = 0
    if media_info and media_info.video_tracks:
        raw_height = media_info.video_tracks[0].height
        height = int(raw_height) if raw_height else 0

    def render(token_string: str) -> str | None:
        return TokenReplacer(
            media_input_obj=media,
            media_search_obj=search,
            token_string=token_string,
            colon_replace=ColonReplace.KEEP,
            flatten=True,
            file_name_mode=False,
            token_type=FileToken,
            unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
            override_tokens=overrides,
            season_number=season,
            episode_number=episodes[0] if episodes else None,
        ).get_output()

    # The source the conditions are asked about is the one the `{source}`
    # token prints, not the argument above -- the same question production
    # asks, and the reason `source=None` is a case a test can write. Deriving
    # it from the local instead is what hid the BeyondHD ordering defect: the
    # token and the condition were fed one value by construction, so they
    # could not disagree here the way they did in the app.
    rendered_source = (render("{source}") or "").lower()
    release = ReleaseProperties(
        is_remux=bool(overrides.get("remux")),
        is_dvd="dvd" in rendered_source,
        is_optical_source="dvd" in rendered_source or "bluray" in rendered_source,
        resolution=height,
        hdr_identity=resolve_hdr_identity(media_info),
        season=season,
        episodes=episodes,
    )

    output = render_tracker_title(
        tracker,
        release,
        render=render,
        global_template="",
        global_colon=ColonReplace.KEEP,
    )
    assert output is not None
    return output


AUDIO_LAST = (TrackerSelection.AITHER, TrackerSelection.LST)


@pytest.mark.parametrize("tracker", AUDIO_LAST)
def test_remux_puts_hdr_and_video_codec_before_the_audio(
    tracker: TrackerSelection,
) -> None:
    """Aither: "Source REMUX HDR VideoCodec AudioCodec Channels Metadata".

    Compare Aither's own example, "X-Men: Days of Future Past 2014 2160p UHD
    BluRay REMUX HDR HEVC DTS-HD MA 7.1-FraMeSToR", and LST's, "The Lord of
    the Rings: The Two Towers 2002 2160p UHD BluRay REMUX DV HDR HEVC TrueHD
    7.1 Atmos-FraMeSToR".
    """
    rendered = _render(tracker, REMUX_NAME, "UHD BluRay")

    assert rendered == (
        "Movie Name 2026 REPACK 2160p UHD BluRay REMUX DV HDR HEVC "
        "TrueHD 7.1 Atmos-SomeGroup"
    )


@pytest.mark.parametrize("tracker", AUDIO_LAST)
def test_encode_puts_the_audio_before_hdr_and_video_codec(
    tracker: TrackerSelection,
) -> None:
    """The other half of the split: "Source AudioCodec Channels Metadata HDR
    VideoCodec", as in Aither's "Halo S01 2160p UHD BluRay TrueHD 7.1 Atmos DV
    HDR x265-Stelks"."""
    rendered = _render(tracker, ENCODE_NAME, "BluRay")

    assert rendered == (
        "Movie Name 2026 2160p BluRay TrueHD 7.1 Atmos DV HDR x265-SomeGroup"
    )


def test_lst_formats_eac3_atmos_as_codec_channels_atmos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pin LST's documented order and its DDP -> DD+ spelling together.

    A test using TrueHD alone would not exercise LST's character-map rule,
    whose lookahead only matches when the channel layout immediately follows
    the codec.
    """
    media = deepcopy(_media(WEB_NAME))
    audio = next(iter(media.file_list_mediainfo.values())).audio_tracks[0]
    audio.channel_s = 6
    audio.other_channel_s = ["6 channels"]
    audio.channel_positions = "L R C LFE Ls Rs"
    monkeypatch.setattr(
        "nfotokens.replacer.AudioCodecs.get_codec",
        lambda *_args: "DDP Atmos",
    )
    composition = TITLE_RULES[TrackerSelection.LST].composition
    normalisation = TITLE_RULES[TrackerSelection.LST].normalisation
    assert composition is not None

    overrides = {**_claim_overrides(WEB_NAME), "source": "WEB-DL"}
    release = ReleaseProperties(resolution=2160, hdr_identity="DV HDR10")
    rendered = TokenReplacer(
        media_input_obj=media,
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        token_string=compose_token_string(composition, release),
        colon_replace=ColonReplace.KEEP,
        flatten=True,
        file_name_mode=False,
        token_type=FileToken,
        unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
        override_tokens=overrides,
    ).get_output()

    assert rendered is not None
    normalised = normalise_title(
        rendered, normalisation, global_colon=ColonReplace.KEEP
    )
    assert "DD+ 5.1 Atmos" in normalised
    assert "DD+ Atmos 5.1" not in normalised


# The checked trackers whose entries still compose. ReelFliX is checked
# too, but its rule 4 allows any order, so it renders the user's global
# template and has no composition to assert through `_render`.
COMPOSING_CHECKED = (
    TrackerSelection.AITHER,
    TrackerSelection.LST,
    TrackerSelection.BEYOND_HD,
)

TRANSCRIBED_FOUR = (
    TrackerSelection.DARK_PEERS,
    TrackerSelection.SHARE_ISLAND,
    TrackerSelection.UPLOAD_CX,
    TrackerSelection.ONLY_ENCODES,
)


# The two whose remux order ends on `{atmos}`, so an empty one falls
# against the tag. BeyondHD and the four transcribed put the codec last.
REMUX_AUDIO_LAST = (
    TrackerSelection.AITHER,
    TrackerSelection.LST,
)


@pytest.mark.parametrize("tracker", REMUX_AUDIO_LAST)
def test_a_non_atmos_remux_leaves_no_gap_before_the_tag(
    tracker: TrackerSelection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last component of these two's remux order is `{atmos}`.

    On anything but an Atmos track it renders empty, and the join left the
    space that would have preceded it sitting against the tag's own hyphen:
    "DTS-HD MA 7.1 -SomeGroup". Collapsing runs of whitespace never saw it,
    because one space is not a run. DTS-HD MA is the common remux audio, so
    this was the ordinary case rather than an edge one, and it contradicts
    Aither's published example, which ends "DTS-HD MA 7.1-FraMeSToR".
    """
    monkeypatch.setattr(
        "nfotokens.replacer.AudioCodecs.get_codec",
        lambda *_args: "DTS-HD MA",
    )

    rendered = _render(tracker, REMUX_NAME, "UHD BluRay")

    assert " -" not in rendered
    assert rendered.endswith("7.1-SomeGroup")


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED + TRANSCRIBED_FOUR)
def test_no_entry_ships_a_gap_before_its_tag(
    tracker: TrackerSelection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same guard for every composing entry, whatever sits last.

    Which component ends a composition is a rule that can change; that an
    empty one must not strand a space against the tag cannot.
    """
    monkeypatch.setattr(
        "nfotokens.replacer.AudioCodecs.get_codec",
        lambda *_args: "DTS-HD MA",
    )

    for name, source in (
        (REMUX_NAME, "UHD BluRay"),
        (ENCODE_NAME, "BluRay"),
        (WEB_NAME, "WEB-DL"),
    ):
        assert " -" not in _render(tracker, name, source)


@pytest.mark.parametrize("tracker", (TrackerSelection.LST, TrackerSelection.AITHER))
def test_hdr10_plus_is_spelled_with_a_plus(tracker: TrackerSelection) -> None:
    """NfoForge spells the identity "HDR10Plus"; three trackers publish "+".

    The entry's vocabulary is what converts it. Without that row the token's
    own spelling shipped, so LST's published example -- which ends
    "DV HDR10+ H.265-NTb" -- came out as "DV HDR10Plus".
    """
    entry = TITLE_RULES[tracker]
    assert entry.normalisation.vocabulary["HDR10Plus"] == "HDR10+"

    normalisation = entry.normalisation
    for identity, expected in (("HDR10+", "HDR10+"), ("DV HDR10+", "DV HDR10+")):
        composition = entry.composition
        assert composition is not None
        rule = _dynamic_range_rule(composition)
        raw = resolve_dynamic_range(
            rule, ReleaseProperties(resolution=2160, hdr_identity=identity), None
        )
        assert raw is not None
        spelled = normalise_title(raw, normalisation, global_colon=ColonReplace.KEEP)
        assert spelled == expected


@pytest.mark.parametrize("tracker", TRANSCRIBED_FOUR)
def test_a_transcribed_entry_keeps_both_shipped_rewrites(
    tracker: TrackerSelection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Their shipped `mvr_title_replace_map` carried exactly two rules.

    `DDP -> DD+` and `hdr10plus -> HDR10+`, on all four. The config is the
    only source these entries have, so dropping a rule it carried is drift
    rather than a decision -- unlike `{title_clean}`, which was departed
    from deliberately and said so.
    """
    vocabulary = TITLE_RULES[tracker].normalisation.vocabulary
    assert vocabulary["DDP"] == "DD+"
    assert vocabulary["HDR10Plus"] == "HDR10+"

    monkeypatch.setattr(
        "nfotokens.replacer.AudioCodecs.get_codec", lambda *_args: "DDP"
    )
    rendered = _render(tracker, WEB_NAME, "WEB-DL")

    assert "DD+ " in rendered
    assert "DDP" not in rendered


def test_beyondhd_glues_dd_to_its_channel_layout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """BeyondHD's exception: "DD5.1", but "DDP 5.1" stays spaced.

    The uploader enforced this and was deleted with it. A vocabulary row
    cannot express it -- the layout varies, and any row would have to avoid
    matching the DDP form that the same rule leaves alone.
    """
    monkeypatch.setattr("nfotokens.replacer.AudioCodecs.get_codec", lambda *_args: "DD")
    assert "DD7.1" in _render(TrackerSelection.BEYOND_HD, WEB_NAME, "WEB-DL")

    monkeypatch.setattr(
        "nfotokens.replacer.AudioCodecs.get_codec", lambda *_args: "DDP"
    )
    ddp = _render(TrackerSelection.BEYOND_HD, WEB_NAME, "WEB-DL")
    assert "DDP 7.1" in ddp
    assert "DDP7.1" not in ddp


@pytest.mark.parametrize(
    ("name", "source", "expected"),
    [
        (ENCODE_NAME, "BluRay", "BluRay 2160p"),
        (REMUX_NAME, "UHD BluRay", "UHD BluRay 2160p"),
        (ENCODE_NAME, "DVD", "DVD 2160p"),
        (WEB_NAME, "WEB-DL", "2160p AMZN WEB-DL"),
    ],
    ids=["encode", "remux", "dvd", "web"],
)
def test_beyondhd_leads_an_optical_source_with_the_source(
    name: str, source: str, expected: str
) -> None:
    """BeyondHD writes "BluRay 1080p" where the other three write "1080p
    BluRay". Web is the exception: the resolution still comes first, which
    keeps the service abbreviation against WEB-DL where every tracker
    asking for one wants it.

    The DVD row pairs a source with the fixture's own 2160p, which no real
    release does. What it pins is the branch rather than the pairing -- a
    DVD is optical, so it leads on the same rule as the two Blu-ray shapes
    rather than by way of the codec-first order it separately triggers.
    """
    assert expected in _render(TrackerSelection.BEYOND_HD, name, source)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (ENCODE_NAME, "UHD BluRay 2160p"),
        (WEB_NAME, "2160p AMZN WEB-DL"),
    ],
    ids=["optical", "web"],
)
def test_beyondhd_orders_by_the_source_it_printed_not_the_one_it_was_told(
    name: str, expected: str
) -> None:
    """The same two branches with no source override at all.

    This is the defect that shipped: `is_optical_source` read the override
    token while `{source}` fell back to detection, so a run that never set
    one printed "UHD BluRay" beside a condition answering false, and every
    BeyondHD title from it was ordered the web way -- "1080p BluRay" for a
    disc. The web row is the control: detection has to be able to answer
    false as well, or leading with the source would just be unconditional.
    """
    assert expected in _render(TrackerSelection.BEYOND_HD, name, None)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("UHD BluRay", "IMAX Directors Cut Subbed REPACK UHD BluRay 2160p"),
        ("WEB-DL", "IMAX Directors Cut Subbed REPACK 2160p AMZN WEB-DL"),
    ],
    ids=["optical", "web"],
)
def test_beyondhd_states_frame_size_cut_and_localization_before_the_source(
    source: str, expected: str
) -> None:
    """Frame size, cut and localization, in that order, against the source.

    The group travels with the source under the same optical rule, so a
    WEB-DL reads the same up to the point where the resolution and source
    swap places. REPACK keeps its own position between the group and the
    source rather than moving with either.

    The service is supplied rather than detected because the name carries
    none, and it is supplied for both rows: the optical branch has no
    `{streaming_service}` component, so an explicit choice cannot put one in
    a Blu-ray title.
    """
    rendered = _render(
        TrackerSelection.BEYOND_HD, CLAIMED_NAME, source, streaming_service="AMZN"
    )

    assert f"Movie Name 2026 {expected} " in rendered


@pytest.mark.parametrize("tracker", REMUX_AUDIO_LAST)
def test_the_other_two_order_the_cut_first_and_state_no_subbed(
    tracker: TrackerSelection,
) -> None:
    """The control, so the BeyondHD test above is about BeyondHD.

    Aither and LST write the cut ahead of the frame size, and their
    vocabulary maps "Subbed" to nothing -- so a subbed release is named as
    one on BeyondHD alone. ReelFliX suppresses "Subbed" the same way, on
    the user's global template rather than a composition.

    The apostrophe is these two imposing their published spelling, which
    BeyondHD does not; `test_the_published_cut_spellings_reach_the_title`
    is where that is the subject rather than an incidental.
    """
    rendered = _render(tracker, CLAIMED_NAME, "UHD BluRay")

    assert "Director's Cut IMAX" in rendered
    assert "Subbed" not in rendered


def test_lst_drops_a_theatrical_cut_from_the_title() -> None:
    """LST forbids "Theatrical" and "Theatrical Cut" in a release name.

    It shipped one anyway: {cut} classifies theatrical as a Cut, and no
    entry's vocabulary touched an edition term, so a theatrical release
    reached LST as "... 2026 Theatrical Cut 2160p ...".

    The neighbours are asserted together rather than separately, so the
    suppressed component cannot leave the doubled space behind that closing
    it is the other half of.
    """
    rendered = _render(TrackerSelection.LST, THEATRICAL_NAME, "UHD BluRay")

    assert "Theatrical" not in rendered
    assert "Movie Name 2026 2160p UHD BluRay" in rendered
    assert "  " not in rendered


def test_aither_keeps_a_theatrical_cut() -> None:
    # The control, so the test above is about LST rather than about {cut}.
    # Aither allows the cut, and it keeps its place ahead of the resolution;
    # so does ReelFliX, asserted on its vocabulary below, where allowing is
    # carrying no row to suppress it.
    rendered = _render(TrackerSelection.AITHER, THEATRICAL_NAME, "UHD BluRay")

    assert "Movie Name 2026 Theatrical Cut 2160p" in rendered


@pytest.mark.parametrize("tracker", REMUX_AUDIO_LAST)
@pytest.mark.parametrize(
    ("name", "expected", "superseded"),
    [
        (DIRECTORS_NAME, "Director's Cut", "Directors Cut"),
        (EXTENDED_NAME, "Extended", "Extended Cut"),
    ],
    ids=["directors", "extended"],
)
def test_the_published_cut_spellings_reach_the_title(
    tracker: TrackerSelection, name: str, expected: str, superseded: str
) -> None:
    """All four guides write "Director's Cut" and "Extended".

    NfoForge's table answers "Directors Cut" and "Extended Cut", and it has
    to keep doing so: those names are internal identities that
    BHDEdition.from_nfoforge_edition and PTP's _remaster_title key on, and
    they are the filename spelling, where an apostrophe is unwanted. So the
    guide's spelling is imposed by a vocabulary row, which runs on the title
    and nothing else -- which is why this was recorded as an unfixable gap
    for as long as the table was thought to be the only place to fix it.
    """
    rendered = _render(tracker, name, "UHD BluRay")

    assert expected in rendered
    assert superseded not in rendered


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Movie Name 2026 Directors Cut 2160p", "Movie Name 2026 Director's Cut 2160p"),
        ("Movie Name 2026 Extended Cut 2160p", "Movie Name 2026 Extended 2160p"),
    ],
    ids=["directors", "extended"],
)
def test_blutopia_imposes_the_same_spellings_on_the_user_template(
    raw: str, expected: str
) -> None:
    """Blutopia publishes ReelFliX's cut rules and composes no layout.

    Normalisation applies either way, so its rows reach the global template
    the user writes. Asserted through `normalise_title` rather than
    `_render`, because an entry with no composition has no title of its own
    for a fixture name to produce.
    """
    normalisation = TITLE_RULES[TrackerSelection.BLUTOPIA].normalisation

    assert (
        normalise_title(raw, normalisation, global_colon=ColonReplace.KEEP) == expected
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Movie Name 2026 DDP 5.1 x264-GRP", "Movie Name 2026 DD+ 5.1 x264-GRP"),
        ("Movie Name 2026 HYBRID 2160p-GRP", "Movie Name 2026 Hybrid 2160p-GRP"),
        ("Movie Name 2026 Dual Audio 5.1-GRP", "Movie Name 2026 Dual-Audio 5.1-GRP"),
        ("Movie Name 2026 Subbed 2160p-GRP", "Movie Name 2026 2160p-GRP"),
        ("Movie Name 2026 HDR10Plus x265-GRP", "Movie Name 2026 HDR10+ x265-GRP"),
        ("Movie Name 2026 Directors Cut 2160p", "Movie Name 2026 Director's Cut 2160p"),
        ("Movie Name 2026 Extended Cut 2160p", "Movie Name 2026 Extended 2160p"),
        ("Movie Name 2026 2160p PQ x265-GRP", "Movie Name 2026 2160p PQ10 x265-GRP"),
        (
            "Movie Name 2026 Theatrical Cut 2160p",
            "Movie Name 2026 Theatrical Cut 2160p",
        ),
    ],
    ids=[
        "ddp",
        "hybrid",
        "dual-audio",
        "subbed",
        "hdr10plus",
        "directors",
        "extended",
        "pq",
        "theatrical",
    ],
)
def test_reelflix_imposes_its_spellings_on_the_user_template(
    raw: str, expected: str
) -> None:
    """ReelFliX's rule 4: "The elements do not need to be in a specific
    order, but every required element must be present and clearly
    readable."

    So it composes no layout, and the user's global template supplies the
    elements in whatever order it carries them. What the rules fix is the
    spelling of each element, and those rows reach the template through
    normalisation exactly as Blutopia's do above. The PQ row is keyed on
    the token's own spelling of the identity, which is "PQ". The last row
    pins the other half of LST's theatrical rule, which ReelFliX does not
    share: allowing a cut is carrying no row to suppress it.
    """
    normalisation = TITLE_RULES[TrackerSelection.REELFLIX].normalisation

    assert (
        normalise_title(raw, normalisation, global_colon=ColonReplace.KEEP) == expected
    )


def test_beyondhd_keeps_the_table_spelling() -> None:
    # The control for both tests above. BeyondHD's cut rules have not been
    # gathered, and title_rules.py holds an ungathered tracker to what it
    # already did rather than assuming it matches its neighbours.
    rendered = _render(TrackerSelection.BEYOND_HD, DIRECTORS_NAME, "UHD BluRay")

    assert "Directors Cut" in rendered


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_web_releases_are_spelled_web_dl(tracker: TrackerSelection) -> None:
    """Each of these trackers requires "WEB-DL".

    QualitySelection.WEB_DL was "WEBDL", and that value goes straight into the
    title -- both when the source is detected and when the chosen Quality
    combo supplies it as an override, since the combo's item text *is* the
    enum value.
    """
    rendered = _render(tracker, ENCODE_NAME, "WEB-DL")

    assert " WEB-DL " in rendered
    assert "WEBDL" not in rendered


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_a_legacy_webdl_override_is_canonicalized(tracker: TrackerSelection) -> None:
    """A job saved before the rename replays "WEBDL" from its stored
    dynamic_data, and must still render the current spelling."""
    rendered = _render(tracker, ENCODE_NAME, "WEBDL")

    assert " WEB-DL " in rendered
    assert "WEBDL" not in rendered


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_repack_survives_into_the_tracker_title(tracker: TrackerSelection) -> None:
    """Aither and LST both require REPACK in the title.

    `{re_release}` is gated on parse_filename_attributes, which
    generate_tracker_title never used to pass -- so the token sat in the
    packaged template resolving to nothing on every upload.
    """
    assert "REPACK" in _render(tracker, REMUX_NAME, "UHD BluRay")


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_a_remux_keeps_the_container_codec_name(tracker: TrackerSelection) -> None:
    """A remux is HEVC/AVC; only an encode is x265/x264. Remux detection used
    to read the override alone, so a remux with no override was named as an
    encode."""
    rendered = _render(tracker, REMUX_NAME, "UHD BluRay")

    assert "HEVC" in rendered
    assert "x265" not in rendered


@pytest.mark.parametrize("tracker", (TrackerSelection.BEYOND_HD, TrackerSelection.LST))
def test_beyondhd_and_lst_tag_an_untagged_release_nogroup(
    tracker: TrackerSelection,
) -> None:
    """BeyondHD's rules name the exact spelling, and LST's own
    published example ends "x264-NOGROUP"."""
    rendered = _render(tracker, ENCODE_NAME, "BluRay", release_group="")

    assert rendered.endswith("-NOGROUP")
    for wrong in ("NoGroup", "NOGRP", "NOTAG"):
        assert wrong not in rendered


def test_aither_leaves_an_untagged_release_bare() -> None:
    """Aither asks for no placeholder: no group, no tag, no separator.

    LST does not belong beside it: its own published example is
    "Transformers 2007 DVDRip DD 5.1 x264-NOGROUP", and it is asserted
    with BeyondHD below. ReelFliX publishes the same preference ("we
    would prefer to leave the group tag blank"), but with no composition
    the tag is the user's template's to carry, and the shipped default
    writes it in the optional form.
    """
    rendered = _render(TrackerSelection.AITHER, ENCODE_NAME, "BluRay", release_group="")

    assert not rendered.endswith("-")
    assert "NOGROUP" not in rendered


@pytest.mark.parametrize("tracker", AUDIO_LAST)
def test_series_titles_carry_the_same_ordering_rule(tracker: TrackerSelection) -> None:
    """An episode must not be ordered one way and a film another.

    One entry serves both media types, so this is now a statement about
    the same composition rather than about two templates agreeing.
    """
    remux = _render(tracker, REMUX_NAME, "UHD BluRay", season=1, episodes=(2,))
    encode = _render(tracker, ENCODE_NAME, "BluRay", season=1, episodes=(2,))

    assert remux.index("{}".format("HEVC")) < remux.index("TrueHD")
    assert encode.index("TrueHD") < encode.index("x265")


def test_lst_series_titles_carry_no_episode_title() -> None:
    """LST's series template has no episode-title slot and none of its
    examples use one ("The Agency 2024 S01E10 2160p PMTP WEB-DL DD+ 5.1 DV
    HDR10+ H.265-NTb"). Aither's examples do, so the two differ on purpose."""
    lst = TITLE_RULES[TrackerSelection.LST].composition
    aither = TITLE_RULES[TrackerSelection.AITHER].composition
    assert lst is not None
    assert aither is not None

    assert "{episode_title_exact}" not in lst.components
    assert "{episode_title_exact}" in aither.components


# The three shapes a series release comes in, and the designator each gets.
# A season pack maps no episode; a span maps a range.
SINGLE_EPISODE = (1, (2,))
SEASON_PACK = (1, ())
EPISODE_SPAN = (1, (1, 2, 3))


@pytest.mark.parametrize(
    ("season", "episodes", "expected"),
    [
        (*SINGLE_EPISODE, f"Show Name S01E02 {EPISODE_TITLE} 2160p BluRay"),
        (*SEASON_PACK, "Show Name S01 2160p BluRay"),
        (*EPISODE_SPAN, "Show Name S01E01-03 2160p BluRay"),
    ],
    ids=["single episode", "season pack", "episode span"],
)
def test_aither_carries_an_episode_title_for_a_single_episode_only(
    season: int, episodes: tuple[int, ...], expected: str
) -> None:
    """Aither's examples name the episode, and only one episode has a name.

    A season pack has no episode to name. A span has several, so naming it
    after the first would assert that one episode's title describes all of
    them. Neither suppression lives in Aither's entry -- the entry carries
    `{episode_title_exact}` unconditionally and no omit rule mentions it --
    so both come from the token, which every tracker shares.
    """
    composition = TITLE_RULES[TrackerSelection.AITHER].composition
    assert composition is not None
    assert "{episode_title_exact}" in composition.components
    for rule in composition.omit:
        assert "{episode_title_exact}" not in rule.components

    rendered = _render(
        TrackerSelection.AITHER, ENCODE_NAME, "BluRay", season=season, episodes=episodes
    )

    assert rendered.startswith(expected)
    assert rendered.endswith("TrueHD 7.1 Atmos DV HDR x265-SomeGroup")


@pytest.mark.parametrize(
    ("season", "episodes", "designator"),
    [
        (*SINGLE_EPISODE, "S01E02"),
        (*SEASON_PACK, "S01"),
        (*EPISODE_SPAN, "S01E01-03"),
    ],
    ids=["single episode", "season pack", "episode span"],
)
def test_lst_carries_no_episode_title_in_any_shape(
    season: int, episodes: tuple[int, ...], designator: str
) -> None:
    """LST is unaffected across all three, which is the control.

    Had the span suppression been written into Aither's entry instead of the
    shared token, LST would read identically here for the wrong reason -- so
    this is asserted alongside the entry check in the Aither test above,
    which is what tells the two apart.
    """
    rendered = _render(
        TrackerSelection.LST, ENCODE_NAME, "BluRay", season=season, episodes=episodes
    )

    assert rendered == (
        f"Show Name {designator} 2160p BluRay TrueHD 7.1 Atmos DV HDR x265-SomeGroup"
    )
    assert EPISODE_TITLE not in rendered


@pytest.mark.parametrize(
    "tracker",
    (
        TrackerSelection.DARK_PEERS,
        TrackerSelection.SHARE_ISLAND,
        TrackerSelection.UPLOAD_CX,
        TrackerSelection.ONLY_ENCODES,
    ),
)
@pytest.mark.parametrize(
    ("season", "episodes", "designator", "names_the_episode"),
    [
        (*SINGLE_EPISODE, "S01E02", True),
        (*SEASON_PACK, "S01", False),
        (*EPISODE_SPAN, "S01E01-03", False),
    ],
    ids=["single episode", "season pack", "episode span"],
)
def test_a_transcribed_entry_serves_series_as_well_as_film(
    tracker: TrackerSelection,
    season: int,
    episodes: tuple[int, ...],
    designator: str,
    names_the_episode: bool,
) -> None:
    """These four were transcribed from a film-only shipped override.

    An entry has no media-type split, so its composition governs their
    series titles too, where the user's global template used to. The config
    said nothing about series, so the shape follows every other tracker
    here: name the episode where there is one episode to name, and let the
    shared token suppress it for a pack or a span.
    """
    rendered = _render(tracker, ENCODE_NAME, "BluRay", season=season, episodes=episodes)

    assert f"Show Name {designator} " in rendered
    assert (EPISODE_TITLE in rendered) is names_the_episode
    # {release_year} is omitted for a series, so the year must not survive
    assert "2026" not in rendered
    assert "  " not in rendered
    assert not rendered.endswith(("-", ".", "_"))
    assert rendered.endswith("-SomeGroup")


def test_lst_bands_a_double_episode_and_ranges_a_longer_span() -> None:
    """LST's rule is `S##E##E##` at exactly two and `S##E##-##` above.

    No single `multi_episode_style` produces both, which is why the
    designator is a composition field rather than that user setting. Aither
    ranges at two, so the same release is designated differently per
    tracker.
    """
    double = _render(
        TrackerSelection.LST, ENCODE_NAME, "BluRay", season=1, episodes=(1, 2)
    )
    many = _render(
        TrackerSelection.LST, ENCODE_NAME, "BluRay", season=1, episodes=(1, 2, 3)
    )
    aither_double = _render(
        TrackerSelection.AITHER, ENCODE_NAME, "BluRay", season=1, episodes=(1, 2)
    )

    assert "Show Name S01E01E02 " in double
    assert "Show Name S01E01-03 " in many
    assert "Show Name S01E01-02 " in aither_double


@pytest.mark.parametrize(
    "punctuated", ["Who Are You?", "Chapter 1: The Beginning", "Face/Off"]
)
def test_aither_renders_a_film_and_an_episode_title_identically(
    punctuated: str,
) -> None:
    """Aither is the only entry carrying {episode_title_exact}.

    Its film template carries {title_exact}, which applies no formatting, so
    a punctuated film title reaches the tracker as typed. The episode token
    used to strip `[:\\/<>?*"|]` first, which meant the two halves of one
    tracker's entry disagreed about the same string -- and, for the colon,
    disagreed with Aither's own colon_replace setting, which is KEEP.
    """
    path = Path(ENCODE_NAME)
    # One payload carrying the same string as the series name and as the
    # episode name, so {title_exact} and {episode_title_exact} are asked the
    # same question.
    media_input = replace(
        EXAMPLE_MEDIA_INPUT_PAYLOAD,
        input_path=path,
        file_list=[path],
        media_type=MediaType.SERIES,
        series_episode_map={
            path: {
                "season": 1,
                "episode": 2,
                "episode_name": punctuated,
                "episode_data": {
                    "seasonNumber": 1,
                    "number": 2,
                    "name": punctuated,
                },
            }
        },
    )
    search = MediaSearchPayload(
        media_type=MediaType.SERIES,
        title=punctuated,
        tvdb_data={"episodes": [{"seasonNumber": 1, "number": 2, "name": punctuated}]},
    )

    normalisation = TITLE_RULES[TrackerSelection.AITHER].normalisation
    assert normalisation.colon is not None
    for episode_format in EpisodeFormat:
        rendered = TokenReplacer(
            media_input_obj=media_input,
            media_search_obj=search,
            token_string="{title_exact}|{episode_title_exact}",  # noqa: S106 - NFO template token string used as test fixture data, not a credential
            colon_replace=normalisation.colon,
            flatten=True,
            file_name_mode=False,
            token_type=FileToken,
            unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
            season_number=1,
            episode_number=2,
        ).get_output()

        assert rendered is not None
        film, episode = rendered.split("|")
        assert episode == film == punctuated, (
            f"{episode_format}: film={film!r} episode={episode!r}"
        )


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_a_web_release_carries_its_streaming_service(tracker: TrackerSelection) -> None:
    """Aither's WEB-DL template is "Resolution Service WEB-DL ...", and LST
    lists the service as the *source* for WEB-DLs and WEBRips -- so on both,
    the abbreviation sits immediately before WEB-DL."""
    rendered = _render(tracker, WEB_NAME, "WEB-DL")

    assert " AMZN WEB-DL " in rendered


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_a_non_web_release_carries_no_streaming_service(
    tracker: TrackerSelection,
) -> None:
    """Aither scopes the component to "Web content only". A disc or an encode
    never came from a service, and the AMZN in a filename must not survive a
    source change into a BluRay title."""
    rendered = _render(tracker, WEB_NAME, "BluRay")

    # Two spellings BeyondHD does not share with the other two: an
    # optical source leads its resolution, and Atmos goes with the codec
    # rather than after the channels.
    beyond_hd = tracker is TrackerSelection.BEYOND_HD
    quality = "BluRay 2160p" if beyond_hd else "2160p BluRay"
    audio = "TrueHD Atmos 7.1" if beyond_hd else "TrueHD 7.1 Atmos"

    assert "AMZN" not in rendered
    assert rendered == (f"Movie Name 2026 {quality} {audio} DV HDR x265-SomeGroup")


@pytest.mark.parametrize("tracker", COMPOSING_CHECKED)
def test_an_explicit_service_choice_is_honoured(tracker: TrackerSelection) -> None:
    """The rename page's Service combo has to win over detection -- that is
    the whole point of offering it."""
    rendered = _render(tracker, WEB_NAME, "WEB-DL", streaming_service="PMTP")

    assert " PMTP WEB-DL " in rendered
    assert "AMZN" not in rendered


# -- the designator, from a real payload ----------------------------------
#
# Every test above builds ReleaseProperties by hand. That is right for
# pinning what an entry says and wrong for pinning what a release resolves
# to: a hand-built season pack passes `episodes=()`, which
# `build_series_release_info` never produces for one. A real pack maps every
# file it contains, so its episodes are exactly as populated as a span's.
# The tests below go through the production derivation instead.


def _pack_media(episodes: Sequence[int]):
    """A pack as the app builds one: a file per episode, each mapped."""
    files = [
        Path(f"Show.Name.S01E{number:02d}.2160p.UHD.BluRay.x265-SomeGroup.mkv")
        for number in episodes
    ]
    source_info = next(iter(EXAMPLE_MEDIA_INPUT_PAYLOAD.file_list_mediainfo.values()))
    return replace(
        EXAMPLE_MEDIA_INPUT_PAYLOAD,
        media_type=MediaType.SERIES,
        input_path=Path("Show.Name.S01.2160p.UHD.BluRay.x265-SomeGroup"),
        file_list=files,
        file_list_mediainfo={path: source_info for path in files},
        series_episode_map={
            path: {"season": 1, "episode": number}
            for path, number in zip(files, episodes, strict=True)
        },
    )


def _span_media():
    """One file covering two episodes, which is a span rather than a pack."""
    path = Path("Show.Name.S01E01E02.2160p.UHD.BluRay.x265-SomeGroup.mkv")
    source_info = next(iter(EXAMPLE_MEDIA_INPUT_PAYLOAD.file_list_mediainfo.values()))
    return replace(
        EXAMPLE_MEDIA_INPUT_PAYLOAD,
        media_type=MediaType.SERIES,
        input_path=path,
        file_list=[path],
        file_list_mediainfo={path: source_info},
        series_episode_map={path: {"season": 1, "episode": 1, "episode_end": 2}},
    )


def _search_listing(season_length: int | None) -> MediaSearchPayload:
    """A search payload whose TVDB data lists a season of `season_length`.

    ``None`` carries no TVDB data at all, which is the state a lookup that
    failed or was skipped leaves behind.
    """
    tvdb_data = (
        {
            "episodes": [
                {"seasonNumber": 1, "number": number}
                for number in range(1, season_length + 1)
            ]
        }
        if season_length is not None
        else None
    )
    return MediaSearchPayload(
        media_type=MediaType.SERIES, title=SERIES_TITLE, tvdb_data=tvdb_data
    )


def _designator_for(media, search: MediaSearchPayload | None = None) -> str:
    """The designator a payload resolves to, through the production path."""
    release_info = build_series_release_info(media)
    context = ProcessingContext(
        media_input=media,
        media_search=search if search is not None else EXAMPLE_SEARCH_PAYLOAD,
    )
    backend = object.__new__(ProcessBackEnd)
    release = backend._release_properties(context, release_info, "")

    composition = TITLE_RULES[TrackerSelection.AITHER].composition
    assert composition is not None
    token_string = compose_token_string(composition, release)
    designator = re.search(r"S\d\d(?:E[\dE-]+)?", token_string)
    assert designator is not None, token_string
    return designator.group(0)


def test_a_whole_season_is_designated_by_its_season_alone() -> None:
    """A release covering every episode TVDB lists for the season is "S01".

    The range says nothing a reader wants when the release *is* the season,
    and the filename side already agrees: `SeriesReleaseInfo.display_tag`
    and the `{episode_number}` token kwarg both collapse a pack to its
    season, so a title carrying a range disagrees with the filename beside
    it.
    """
    media = _pack_media(range(1, 11))

    assert _designator_for(media, _search_listing(10)) == "S01"


def test_a_partial_pack_keeps_its_episode_range() -> None:
    """Five episodes of a ten-episode season is not the season.

    Collapsing it to "S01" would claim the whole season, which is a worse
    error than an over-precise range: someone downloading it gets half of
    what the title promised.
    """
    media = _pack_media(range(1, 6))

    assert _designator_for(media, _search_listing(10)) == "S01E01-05"


def test_a_pack_missing_a_middle_episode_is_not_the_whole_season() -> None:
    """Completeness is the set of episodes, not the span of their ends.

    A pack of E01-E05 and E07-E10 has ends of 1 and 10, so an ends-based
    check would call it complete. It is not: E06 is absent.
    """
    media = _pack_media([*range(1, 6), *range(7, 11)])

    assert _designator_for(media, _search_listing(10)) != "S01"


def test_an_unlistable_season_keeps_its_episode_range() -> None:
    """No TVDB data means the season's length is unknown.

    Unknown resolves to the range rather than to "S01": claiming a complete
    season on absent evidence is the failure that matters, and a range is
    merely more precise than it needs to be.
    """
    media = _pack_media(range(1, 11))

    assert _designator_for(media, _search_listing(None)) == "S01E01-10"


def test_a_single_file_span_keeps_its_episode_range() -> None:
    """The control. One file covering two episodes is not a pack, and its
    range is the whole point of the designator."""
    media = _span_media()
    assert not build_series_release_info(media).is_pack

    assert _designator_for(media, _search_listing(10)) == "S01E01-02"
