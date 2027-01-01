"""The web UI's server for the browser tests (`npm run test:browser` in web/).

The real server and page, on a throwaway data folder, with what reaches outside
replaced: TMDB, dupe checks, making NFOs, uploading and the webhook. Names not
of this machine do not resolve either, so nothing can leave it by mistake.

    python tests/web_server.py [--port 8799] [--fresh]

What a release's file name holds decides what happens to it: "Remake" has two
matches on TMDB, HUNO already has a "Dupe", a "Broken" one fails to upload,
"Graph" has a Dolby Vision graph, TMDB does not know "Lost", and the season has
two files that do not say which episode they are.
With --fresh there is no profile yet.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import traceback
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SANDBOX = Path(tempfile.mkdtemp(prefix="nfoforge-web-tests-"))
# before anything of NfoForge is imported: its log opens in the data folder
os.environ["NFOFORGE_DATA_DIR"] = str(SANDBOX / "data")
os.environ.pop("NFOFORGE_DEV_PLUGINS", None)

PIXEL = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9"
    "awAAAABJRU5ErkJggg=="
)
TEMPLATE = b"Only {{ title }}\n"
SEASON = "{title_clean} S{season_number|zfill(2)}"
EPISODE = SEASON + "E{episode_number|zfill(2)}"

RELEASES = (
    "Bulk.One", "Bulk.Two", "Start", "Remake", "Dupe.One", "Dupe.Two", "Broken", "Approve.One", "Approve.Two", "Phone",
    "Cut.Off", "Graph", "Claim", "Listed", "Hostless", "Genreless", "Lost",
)  # fmt: skip

# for the pictures in the docs (web/tests/pictures.spec.ts)
BUNNY = {"title": "Big Buck Bunny", "original_title": "Big Buck Bunny"}
BUNNY_NFO = """{title}

Video       : x264, 1080p
Audio       : DD 5.1
Source      : BluRay
"""

LONG = (
    "Start.With.a.Very.Long.Name.2024.Directors.Cut.Hybrid.2160p.UHD.BluRay.REMUX."
    "DV.HDR10P.HEVC.TrueHD.7.1.Atmos-GRP"
)

_resolve = socket.getaddrinfo


def _only_here(host: Any, *args: Any, **kwargs: Any) -> Any:
    name = host.decode() if isinstance(host, bytes) else host
    if name not in (None, "", "localhost", "127.0.0.1", "::1"):
        raise OSError(f"The browser tests do not reach {name}")
    return _resolve(host, *args, **kwargs)


def _media() -> Path:
    from tests.conftest import write_sample_media

    folder = SANDBOX / "media"
    folder.mkdir()
    for name in RELEASES:
        write_sample_media(folder / f"{name}.2024.1080p.BluRay.x264-GRP.mkv")
    # beside the others, whose folder the file browser's tests go through
    season = SANDBOX / "series" / "Season.Show.S01.1080p.WEB-DL-GRP"
    season.mkdir(parents=True)
    for name in (
        "Season.Show.S01E01.Hybrid",
        "Unnumbered.A.Hybrid",
        "Unnumbered.B.Hybrid",
    ):
        write_sample_media(season / f"{name}.mkv")
    # these too: one that is slow to upload, a long name, and a pack with a gap
    more = SANDBOX / "more"
    pack = more / "Season.Gap.S01.1080p.WEB-DL-GRP"
    pack.mkdir(parents=True)
    write_sample_media(more / "Slow.2024.1080p.BluRay.x264-GRP.mkv")
    write_sample_media(more / "Slow.Cancel.2024.1080p.BluRay.x264-GRP.mkv")
    write_sample_media(more / f"{LONG}.mkv")
    write_sample_media(more / "Old.Encode.2024.1080p.BluRay.x264-GRP.mkv")
    (more / "Old.Encode_staxrip.log").write_text(
        "x264 [info]: frame I:20 Avg QP:17.39\nencoded 120 frames, 48.00 fps\n",
        encoding="utf-8",
    )
    write_sample_media(more / "By.Hand.2024.1080p.BluRay.x264-GRP.mkv")
    gone = ("Gone", "Gone.Elsewhere", "Gone.Not", "Gone.Cut.Off", "Gone.Back")
    for name in (*gone, "Final.One", "Final.Two", "Final.Three"):
        write_sample_media(more / f"{name}.2024.1080p.BluRay.x264-GRP.mkv")
    for number in range(1, 13):
        if number != 2:
            write_sample_media(pack / f"Season.Gap.S01E{number:02}.1080p.mkv")
    (folder / "shots").mkdir()
    (folder / "shots" / "1.png").write_bytes(base64.b64decode(PIXEL))
    return folder


def _profile() -> None:
    from nfoforge.cli.main import main
    from nfoforge.config.paths import default_paths
    from nfoforge.core import templates
    from nfoforge.logger.nfo_forge_logger import LOG

    LOG.file_logging = True  # conftest turned it off; here it goes to the sandbox
    assert default_paths().state_root.is_relative_to(SANDBOX)
    assert main(["--no-input", "setup", "--no-import"], io.StringIO()) == 0
    templates.create("basic", "{{ title }}\n{{ release_notes }}\n")
    path = default_paths().user_configs / "config.toml"

    from nfoforge.core.profile_settings import read_form, save_changes

    form = read_form("config", path)
    # the media is a second of sound, which has no video to name it by
    changes: dict[str, Any] = {
        "screenshots.screen_shots_enabled": False,
        "movie_management.mvr_enabled": False,
        "series_management.tvr_standard_episode_token": f"{EPISODE} {{hybrid}}",
        "series_management.tvr_standard_title_token": f"{SEASON} {{hybrid}}",
        "series_management.tvr_season_folder_token": f"{SEASON} {{hybrid}}",
    }
    for tracker in ("aither", "huno", "anthelion", "beyond_hd"):
        for field in form.fields().values():
            if not field.path.startswith(f"tracker.{tracker}."):
                continue
            if field.key == "announce_url":
                changes[field.path] = "https://example.invalid/not-a-real-key"
            elif field.kind == "secret":
                changes[field.path] = "not-a-real-key"
            elif field.key == "nfo_template":
                changes[field.path] = "basic"
            elif field.key == "upload_enabled":
                changes[field.path] = True
            elif field.key == "enabled":
                # the others are there to be picked, and not usual ones
                changes[field.path] = tracker in ("aither", "huno")
    known = form.fields()
    save_changes(
        "config", path, form.version, {k: v for k, v in changes.items() if k in known}
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    port = args.port

    import uvicorn

    socket.getaddrinfo = _only_here
    media = _media()
    with patch(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    ):
        if not args.fresh:
            _profile()
        _serve(uvicorn, media, port)


def _serve(uvicorn: Any, media: Path, port: int) -> None:
    from fastapi import Response
    from fastapi.routing import APIRoute
    from pymediainfo import MediaInfo

    from nfoforge.backend.graphs import GRAPHS_DIR_NAME, Graph
    from nfoforge.backend.update_checker import Release
    from nfoforge.backend.upload_retry import TrackerRunOutcome
    from nfoforge.core.workflow.engine import Workflow
    from nfoforge.enums.tracker_selection import TrackerSelection
    from nfoforge.exceptions import ProcessCancelled
    from nfoforge.payloads.tracker_search_result import TrackerSearchResult
    from nfoforge.plugins.api import PLUGIN_API_VERSION
    from nfoforge.server import notify
    from nfoforge.server.app import create_app
    from nfoforge.server.settings import ServerSettings
    from tests.enc0re_site import Enc0reSite
    from tests.test_core.test_draft import NamedProcess
    from tests.test_core.test_workflow_engine import (
        FakeSearch,
        SeriesSearch,
        _row,
        _series_row,
    )
    from tests.test_plugins.test_repositories import plugin_zip

    uploads: list[dict[str, Any]] = []
    notices: list[dict[str, Any]] = []

    class Search(FakeSearch):
        series = False

        async def parse_other_ids(self, *args: object) -> dict[str, Any]:
            search = SeriesSearch if self.series else FakeSearch
            return await search.parse_other_ids(self, *args)  # type: ignore[arg-type]

        def _parse_tmdb_api(self, query: str, mode: object) -> dict[str, Any]:
            self.series = "Season" in query
            if self.series:
                return {"9": _series_row() | {"title": query}}
            if "Lost" in query:
                return {}
            if query.startswith(BUNNY["title"]):
                row = _row("10378", year="2008")
                return {"10378": row | BUNNY | {"raw_data": row["raw_data"] | BUNNY}}
            found = {"1": _row("1") | {"title": query, "original_title": query}}
            if "Remake" in query:
                found["2"] = _row("2") | {
                    "title": query,
                    "original_title": "Das Remake",
                    "plot": "The same story, told again.",
                }
            return found

    class Process(NamedProcess):
        config: Any

        async def dupe_checks(
            self, processing_queue: list[TrackerSelection], **kwargs: Any
        ) -> Any:
            name = kwargs["media_input_payload"].require_input_path().name
            dupe = TrackerSearchResult(name="Dupe One 2024 1080p BluRay x264-OLD")
            return {
                tracker: (
                    tracker,
                    True,
                    [dupe]
                    if "Dupe" in name and tracker is TrackerSelection.HUNO
                    else [],
                )
                for tracker in processing_queue
            }

        def render_release_data(self, *args: Any, **kwargs: Any) -> Any:
            made = super().render_release_data(*args, **kwargs)
            for release in made.values():
                if "Bunny" in release["title"]:
                    release["nfo"] = BUNNY_NFO.format(title=release["title"])
            return made

        def unresolved_prompt_tokens(self, *_args: object) -> list[str]:
            return []

        def make_graphs(self, context: Any, *_args: object) -> Any:
            if "Graph" not in context.media_input.require_input_path().name:
                return {}, []
            folder = context.media_input.require_working_dir() / GRAPHS_DIR_NAME
            folder.mkdir(parents=True, exist_ok=True)
            picture = folder / "dv_graph.png"
            picture.write_bytes(base64.b64decode(PIXEL))
            return {Graph.DOLBY_VISION: picture}, ["HDR10+ graph left out: no tool"]

        def process_trackers(self, **kwargs: Any) -> None:
            name = kwargs["context"].media_input.require_input_path().name
            if "Broken" in name:
                raise RuntimeError("The pretend tracker is down")
            time.sleep(0.2)
            if "Slow" in name:
                say = kwargs["queued_text_update"]
                say("<h3>🌐 Trackers:</h3>")
                for number in range(1, 41):
                    say(f"<br /><span>Pretend step {number}</span>")
                kwargs["queued_status_update"](
                    next(iter(kwargs["process_dict"])), "⚠️ Failed - awaiting action"
                )
                try:
                    raise RuntimeError("The pretend tracker is slow")
                except RuntimeError:
                    kwargs["caught_error"].emit(
                        f"Upload Error: {traceback.format_exc()}"
                    )
                percent = 0
                while not kwargs["stop_requested"]():
                    time.sleep(0.05)
                    percent = (percent + 1) % 100
                    kwargs["progress_bar_cb"](percent)
                    if percent % 20 == 0:
                        say("<br /><span>Still at it</span>")
                raise ProcessCancelled("Stopped when asked")
            self.uploaded = []
            context, given = kwargs["context"], kwargs["process_dict"]
            made = self.render_release_data(context, list(map(TrackerSelection, given)))
            context.shared_data.tracker_release_data.update(made)
            infos = self.config.settings.trackers.by_selection()
            off = []
            for label, data in given.items():
                data["path"].write_bytes(b"d4:infod4:name1:xee")
                nfo = made[TrackerSelection(label)]["nfo"]
                data["path"].with_suffix(".nfo").write_text(nfo, encoding="utf-8")
                tracker = TrackerSelection(label)
                if not self.upload_overrides.get(
                    tracker, infos[tracker].upload_enabled
                ):
                    off.append(label)
            for label in off:
                kwargs["run_outcome_cb"](
                    TrackerSelection(label), TrackerRunOutcome.UPLOAD_DISABLED
                )
            sent = {k: v for k, v in given.items() if k not in off}
            super().process_trackers(**kwargs | {"process_dict": sent})
            if not sent:
                return
            uploads.append(
                {
                    "release": name,
                    "trackers": list(self.uploaded),
                    "nfos": {str(k.name): v for k, v in self.edits.items()},
                    "options": self.tracker_options,
                }
            )

    class MediaInput:
        def __init__(self, _signal: object) -> None:
            pass

        def get_media_info_files(self, files: list[Path]) -> tuple[Any, Any]:
            return {
                path: MediaInfo.parse(path, legacy_stream_display=True)
                for path in files
            }, {}

    def workflow(config: Any, **kwargs: Any) -> Workflow:
        process = Process()
        process.config = config
        fakes: Any = {"process_backend": process, "search_backend": Search({})}
        return Workflow(config, **fakes, **kwargs)

    def take(_url: str, body: dict[str, Any]) -> int:
        notices.append(body)
        return 204

    def record() -> dict[str, Any]:
        return {"media": str(media), "uploads": uploads, "notices": notices}

    def repository() -> dict[str, Any]:
        """A plugin repository with one plugin, read over HTTP like any other."""
        data = plugin_zip()
        file = {
            "url": "plugin.zip",
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        }
        version = {"version": "1.0", "api": PLUGIN_API_VERSION, "files": [file]}
        plugin = {
            "app": "nfoforge",
            "id": "example.one",
            "name": "Example One",
            "summary": "Does nothing",
            "versions": [version | {"changes": "The first one"}],
        }
        template = {
            "app": "nfoforge",
            "name": "Plain",
            "summary": "Only the title",
            "url": "plain.txt",
            "sha256": hashlib.sha256(TEMPLATE).hexdigest(),
            "size": len(TEMPLATE),
        }
        return {
            "schema": 1,
            "name": "Test plugins",
            "plugins": [plugin],
            "templates": [template],
        }

    def template_file() -> Response:
        return Response(TEMPLATE, media_type="text/plain")

    def repository_file() -> Response:
        return Response(plugin_zip(), media_type="application/zip")

    def cut_off(draft: str) -> None:
        """Leave the draft as a restart in the middle of its upload would."""
        drafts = app.state.drafts
        drafts._open[draft].prepare_upload(["AITHER", "HUNO"])
        del drafts._open[draft]

    def reopen(draft: str) -> None:
        """Have the draft read from disk again, as after a restart."""
        del app.state.drafts._open[draft]

    def radarr() -> dict[str, str]:
        return {"appName": "Radarr", "version": "5.1"}

    enc0re = Enc0reSite()

    def enc0re_owner(owner: str = "") -> dict[str, str]:
        """Have the release be this member's on the pretend Enc0re, or free."""
        enc0re.owner = owner
        return {"url": enc0re.url}

    def new_version(version: str) -> None:
        """Have GitHub's latest release be this one."""
        app.state.updates.release = Release(
            version, "https://github.com/jesterr0/NfoForge/releases", "## Fixed\n- It"
        )

    with (
        patch("nfoforge.server.drafts.Workflow", workflow),
        patch("nfoforge.core.workflow.steps.MediaInputBackEnd", MediaInput),
        patch.object(notify, "_post", take),
    ):
        app = create_app(ServerSettings(data_dir=SANDBOX / "data", port=port))
        # ahead of the page's own route, which takes every address left
        app.router.routes[:0] = [
            APIRoute("/api/tests/record", record),
            APIRoute("/api/tests/plugins.json", repository),
            APIRoute("/api/tests/plugin.zip", repository_file),
            APIRoute("/api/tests/plain.txt", template_file),
            APIRoute("/tests/radarr/api/v3/system/status", radarr),
            APIRoute("/api/tests/enc0re", enc0re_owner, methods=["POST"]),
            APIRoute("/api/tests/new-version/{version}", new_version, methods=["POST"]),
            APIRoute("/api/tests/cut-off/{draft}", cut_off, methods=["POST"]),
            APIRoute("/api/tests/reopen/{draft}", reopen, methods=["POST"]),
        ]
        print(json.dumps({"sandbox": str(SANDBOX)}), flush=True)
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
