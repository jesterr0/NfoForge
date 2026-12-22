"""The audio and HDR pictures of an NFO: made when asked for, uploaded once."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any, cast

import pytest

from nfoforge.backend import graphs as graphs_module, process as process_module
from nfoforge.backend.graphs import Graph, graphs_in, make_graphs
from nfoforge.backend.jobs.codec import (
    MediaInfoIndex,
    _shared_data_from_dict,
    _shared_data_to_dict,
)
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.utils.example_parsed_movie_data import (
    EXAMPLE_MEDIA_INPUT_PAYLOAD,
    EXAMPLE_SEARCH_PAYLOAD,
)
from nfoforge.backend.utils.stand_in_images import fill_stand_ins, stand_in_graph
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.audio_spectrum import AudioSpectrumError
from nfoforge.enums.image_host import ImageSource
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.enums.url_type import URLType
from nfoforge.exceptions import ImageHostError
from nfoforge.packages.custom_types import (
    DISABLED_HOST,
    ImageHostRef,
    ImageUploadData,
    ImageUploadFromTo,
)
from nfotokens.nf_jinja2 import Jinja2TemplateEngine
from nfotokens.tokens import NfoToken
from tests.test_backend.test_image_retry import (
    LENSDUMP,
    PIXHOST,
    _backend as _image_backend,
    _Upload,
)
from tests.test_backend.test_prepared_jobs import (
    _backend as _prepared_backend,
    _context as _prepared_context,
    _record_titles,
)

AITHER, HUNO = TrackerSelection.AITHER, TrackerSelection.HUNO


def _info(hdr: str = "", codec: str = "HEVC", audio: int = 1) -> Any:
    video = SimpleNamespace(other_hdr_format=[hdr] if hdr else None, format=codec)
    return SimpleNamespace(video_tracks=[video], audio_tracks=[object()] * audio)


BOTH = "Dolby Vision, Version 1.0, Profile 8.1 / SMPTE ST 2094 App 4, HDR10+ Profile B"


@pytest.fixture
def media(tmp_path: Path) -> Path:
    path = tmp_path / "film.mkv"
    path.write_bytes(b"film")
    return path


@pytest.fixture
def tools(tmp_path: Path) -> Any:
    paths = {
        name: tmp_path / name for name in ("ffmpeg", "dovi_tool", "hdr10plus_tool")
    }
    for path in paths.values():
        path.write_bytes(b"")
    return SimpleNamespace(**paths)


# --- making them ----------------------------------------------------------------


def test_the_tokens_in_a_template_say_which_are_wanted() -> None:
    text = "{% if dv_graph %}{{ dv_graph }}{% endif %} {{ audio_spectrum }}"
    assert graphs_in(text) == {Graph.DOLBY_VISION, Graph.AUDIO}
    assert graphs_in("{{ my_dv_graph_x }}") == graphs_in(None) == set()


def test_each_is_made_once_and_only_for_what_the_file_has(
    media: Path, tools: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[set[Graph]] = []

    def hdr(pictures: dict[Graph, Path], *_args: object) -> dict[Graph, str]:
        reads.append(set(pictures))
        pictures[Graph.DOLBY_VISION].write_bytes(b"dv")
        return {Graph.HDR10_PLUS: "hdr10plus_tool says: no"}

    monkeypatch.setattr(graphs_module, "_hdr_graphs", hdr)
    monkeypatch.setattr(graphs_module, "draw_spectrum", lambda *_args: b"png")

    def make(info: Any) -> tuple[dict[Graph, Path], dict[Graph, str]]:
        folder = tmp_path / "graphs"
        return make_graphs(set(Graph), media, info, folder, tools, lambda *_a: None)

    assert make(_info(audio=0)) == ({}, {})
    for _ in range(2):
        made, problems = make(_info(BOTH))
        assert {graph: path.read_bytes() for graph, path in made.items()} == {
            Graph.AUDIO: b"png",
            Graph.DOLBY_VISION: b"dv",
        }
        assert problems == {Graph.HDR10_PLUS: "hdr10plus_tool says: no"}
    # both in one read, and not again
    assert reads == [{Graph.DOLBY_VISION, Graph.HDR10_PLUS}]


def test_what_stands_in_the_way_is_said(
    media: Path, tools: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object) -> bytes:
        raise AudioSpectrumError("FFmpeg is not set up")

    monkeypatch.setattr(graphs_module, "draw_spectrum", broken)
    tools.dovi_tool = None
    wanted = {Graph.AUDIO, Graph.DOLBY_VISION}

    def problems(info: Any) -> dict[Graph, str]:
        return make_graphs(wanted, media, info, tmp_path, tools, lambda *_a: None)[1]

    assert problems(_info(BOTH)) == {
        Graph.AUDIO: "FFmpeg is not set up",
        Graph.DOLBY_VISION: "dovi_tool is not set up: see Settings, Tools",
    }
    assert "not AV1" in problems(_info(BOTH, codec="AV1"))[Graph.DOLBY_VISION]


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", f"import sys; {code}"]


def test_a_film_is_read_once_for_both_tools(tmp_path: Path) -> None:
    size = 5 * 1024 * 1024
    out = tmp_path / "out"
    takes = f"open({str(out)!r}, 'wb').write(sys.stdin.buffer.read())"
    seen: list[float] = []
    failed = graphs_module._read_once(
        _python(f"sys.stdout.buffer.write(b'x' * {size})"),
        {
            Graph.DOLBY_VISION: _python(takes),
            # gives up at once, which must not stop the other
            Graph.HDR10_PLUS: _python("sys.exit('Error: no metadata')"),
        },
        size,
        seen.append,
    )
    assert failed == {Graph.HDR10_PLUS: "hdr10plus_tool says: no metadata"}
    assert out.stat().st_size == size
    assert seen == sorted(seen) and seen[-1] == 99


def test_a_film_cut_short_gives_no_graph(tmp_path: Path) -> None:
    failed = graphs_module._read_once(
        _python("sys.stdout.buffer.write(b'x'); sys.exit('bad file')"),
        {Graph.DOLBY_VISION: _python("sys.stdin.buffer.read()")},
        1,
        lambda _percent: None,
    )
    assert failed == {Graph.DOLBY_VISION: "FFmpeg could not read the video: bad file"}


# --- uploading them -------------------------------------------------------------


@pytest.fixture
def context(media: Path, tmp_path: Path) -> ProcessingContext:
    context = ProcessingContext()
    context.media_input.input_path = media
    context.media_input.file_list = [media]
    context.media_input.file_list_mediainfo = {media: _info(BOTH)}
    context.media_input.working_dir = tmp_path
    for tracker in (AITHER, HUNO):
        _send(context, tracker, PIXHOST)
    return context


def _send(context: ProcessingContext, tracker: TrackerSelection, host: Any) -> None:
    context.shared_data.tracker_image_hosts[tracker] = ImageUploadFromTo(
        ImageSource.IMAGES, host
    )


def _backend(
    upload: _Upload,
    monkeypatch: pytest.MonkeyPatch,
    template: str = "{{ audio_spectrum }} {{ dv_graph }}",
) -> tuple[ProcessBackEnd, list[set[Graph]]]:
    backend = _image_backend(upload)
    backend.config.settings.dependencies = cast(Any, None)
    asked: list[set[Graph]] = []

    def make(wanted: set[Graph], *_args: object) -> Any:
        asked.append(set(wanted))
        # HDR10+ is never there
        return {g: Path(f"{g}.png") for g in wanted if g is not Graph.HDR10_PLUS}, {}

    monkeypatch.setattr(process_module, "make_graphs", make)
    monkeypatch.setattr(backend, "_nfo_template", lambda _tracker: "t", raising=False)
    backend.template_selector_be = cast(
        Any, SimpleNamespace(read_template=lambda name: template)
    )
    return backend, asked


def _handle(
    backend: ProcessBackEnd,
    context: ProcessingContext,
    edits: dict[TrackerSelection, str] | None = None,
) -> Any:
    return backend.handle_graphs(
        context, [AITHER, HUNO], edits or {}, lambda _t: None, lambda _p: None
    )


def test_a_graph_is_uploaded_once_to_each_host(
    context: ProcessingContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    upload = _Upload()
    backend, _asked = _backend(upload, monkeypatch)
    links = _handle(backend, context)
    spectrum = ImageUploadData("https://PIXHOST/0.png", None)
    assert links[AITHER] == links[HUNO]
    assert links[AITHER][Graph.AUDIO] == spectrum
    assert set(links[AITHER]) == {Graph.AUDIO, Graph.DOLBY_VISION}
    # the screenshots' own records are left alone
    assert not context.shared_data.uploaded_images_by_host

    assert _handle(backend, context) == links
    assert len(upload.calls) == 1

    _send(context, HUNO, LENSDUMP)
    assert _handle(backend, context)[HUNO][Graph.AUDIO].url == "https://LENSDUMP/0.png"
    assert len(upload.calls) == 2


def test_without_the_tokens_or_a_host_nothing_is_made(
    context: ProcessingContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    upload = _Upload()
    backend, asked = _backend(upload, monkeypatch, "{{ screen_shots }}")
    assert _handle(backend, context) == {}
    backend, asked = _backend(upload, monkeypatch)
    for tracker in (AITHER, HUNO):
        _send(context, tracker, DISABLED_HOST)
    assert backend.graphs_wanted(context, [AITHER]) == ({}, [AITHER])
    assert _handle(backend, context) == {}
    assert not asked and not upload.calls


def test_an_edited_nfo_gets_the_graphs_it_kept(
    context: ProcessingContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, asked = _backend(_Upload(), monkeypatch)
    edits = {AITHER: f"mine {stand_in_graph('dv_graph').medium_url}", HUNO: "none"}
    links = _handle(backend, context, edits)
    assert asked == [{Graph.DOLBY_VISION}]
    assert fill_stand_ins(edits[AITHER], {}, links[AITHER]) == (
        "mine https://PIXHOST/0.png"
    )
    with pytest.raises(ValueError, match="placeholder"):
        fill_stand_ins(edits[AITHER], {}, {})


def test_a_graph_that_does_not_arrive_stops_the_upload_and_keeps_the_rest(
    context: ProcessingContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, _asked = _backend(_Upload(fail={PIXHOST: {1}}), monkeypatch)
    with pytest.raises(ImageHostError, match="Dolby Vision graph for"):
        _handle(backend, context)
    assert set(context.shared_data.uploaded_graphs[PIXHOST]) == {Graph.AUDIO}
    assert set(_handle(backend, context)[AITHER]) == {Graph.AUDIO, Graph.DOLBY_VISION}


def test_the_review_shows_stand_ins_until_they_are_uploaded(
    context: ProcessingContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend, _asked = _backend(_Upload(), monkeypatch)
    wanted, homeless = backend.graphs_wanted(context, [AITHER])
    assert not homeless
    real = ImageUploadData("https://host/dv.png", None)
    context.shared_data.uploaded_graphs[PIXHOST] = {"dv_graph": real}
    assert backend.stand_in_graphs(context, wanted, [Graph.AUDIO]) == {
        AITHER: {
            Graph.AUDIO: stand_in_graph("audio_spectrum"),
            Graph.DOLBY_VISION: real,
        }
    }


def test_uploaded_graphs_are_saved_with_a_job() -> None:
    context, restored = ProcessingContext(), ProcessingContext()
    graphs = {PIXHOST: {"dv_graph": ImageUploadData("https://host/dv.png", None)}}
    cast(dict[ImageHostRef, Any], context.shared_data.uploaded_graphs).update(graphs)
    saved = _shared_data_to_dict(context, None, MediaInfoIndex({}))
    _shared_data_from_dict(json.loads(json.dumps(saved)), restored)
    assert restored.shared_data.uploaded_graphs == graphs


# --- the tokens -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("more", "expected"),
    [
        ({"graphs": {"dv_graph": "[img]x[/img]"}}, "DV: [img]x[/img]"),
        ({}, ""),
        ({"dummy_screen_shots": True}, "DV: [dv_graph]"),
    ],
)
def test_a_template_leaves_out_a_graph_that_is_not_there(
    more: dict[str, Any], expected: str
) -> None:
    output = TokenReplacer(
        media_input_obj=EXAMPLE_MEDIA_INPUT_PAYLOAD,
        token_string="{% if dv_graph %}DV: {{ dv_graph }}{% endif %}",  # noqa: S106
        media_search_obj=EXAMPLE_SEARCH_PAYLOAD,
        jinja_engine=Jinja2TemplateEngine(),
        token_type=NfoToken,
        **more,
    ).get_output()
    assert (output or "").strip() == expected


def test_a_graph_reaches_the_nfo_as_the_trackers_image_tag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = _prepared_context(tmp_path)
    backend = _prepared_backend(monkeypatch)
    _record_titles(backend, monkeypatch)
    info = backend.config.settings.trackers.by_selection()[AITHER]
    info.url_type, info.image_width = URLType.BBCODE, 500
    given: dict[str, Any] = {}

    def replacer(**kwargs: Any) -> Any:
        given.update(kwargs)
        return SimpleNamespace(get_output=lambda: "nfo")

    monkeypatch.setattr(process_module, "TokenReplacer", replacer)
    link = ImageUploadData("https://host/dv.png", "https://host/dv.th.png")
    backend.render_release_data(
        context, [AITHER], {}, {}, {AITHER: {Graph.DOLBY_VISION: link}}
    )
    assert given["graphs"] == {
        "dv_graph": "[url=https://host/dv.png][img=500]https://host/dv.th.png[/img][/url]"
    }
