"""A draft: its parts, what a change makes stale, saving, and its upload."""

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any, cast

import pytest

from nfoforge.backend.images import ImagesBackEnd
from nfoforge.backend.jobs import load_job
from nfoforge.backend.utils.lookup_cache import LOOKUPS
from nfoforge.config.config import ConfigManager
from nfoforge.core.screenshots.plan import move_to_selected, restore_candidates
from nfoforge.core.series.match import checked_episode_map, file_labels
from nfoforge.core.workflow.answers import AnswerError
from nfoforge.core.workflow.decisions import Decision
from nfoforge.core.workflow.draft import DraftError, Part, ReleaseDraft
from nfoforge.core.workflow.engine import Workflow, WorkflowResult
from nfoforge.core.workflow.events import CollectingSink, TrackerStatus
from nfoforge.core.workflow.steps import Run, ScreenshotChoice, WorkflowError
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.image_host import ImageHost
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.packages.custom_types import ImageHostRef, ImageUploadData
from nfoforge.plugins.api import InputPrepareRequest, PluginDefinition
from tests.test_core.test_upload_review import ReviewedProcess
from tests.test_core.test_workflow_engine import (
    FakeSearch,
    SeriesSearch,
    _request,
    _row,
    _series_row,
    config,
    movie,
    pack,
)

__all__ = ["config", "movie", "pack"]  # fixtures

AITHER, HUNO = TrackerSelection.AITHER, TrackerSelection.HUNO
REMAKES = {"1": _row("1"), "2": _row("2")}


class NamedProcess(ReviewedProcess):
    """Makes NFOs of what they depend on, and counts the duplicate checks."""

    checks = 0
    nfo_templates: Mapping[TrackerSelection, str] = {}

    def _nfo_template(self, tracker: TrackerSelection) -> str | None:
        return self.nfo_templates.get(tracker)

    async def dupe_checks(self, *args: Any, **kwargs: Any) -> Any:
        self.checks += 1
        return await super().dupe_checks(*args, **kwargs)

    def render_release_data(
        self,
        context: Any,
        trackers: list[TrackerSelection],
        *_args: object,
        template_text: str | None = None,
    ) -> dict[TrackerSelection, dict[str, str | None]]:
        name = context.media_input.require_input_path().stem
        if template_text is not None:
            name = f"{template_text}: {name}"
        notes = context.shared_data.release_notes or ""
        return {
            tracker: {"title": name, "nfo": f"{name} {notes}".strip()}
            for tracker in trackers
        }


def _workflow(
    config: ConfigManager,
    process: NamedProcess,
    results: dict[str, dict[str, Any]] | None = None,
    ask: Any = None,
) -> Workflow:
    return Workflow(
        config,
        sink=CollectingSink(),
        ask=ask,
        process_backend=cast(Any, process),
        search_backend=cast(Any, FakeSearch(results or {"42": _row("42")})),
        images_backend=cast(ImagesBackEnd, None),
    )


def _work(draft: ReleaseDraft) -> list[str]:
    """Work until there is nothing to do. Returns the parts, in order."""
    done: list[str] = []
    while (part := draft._next()) is not None:
        done.append(str(part))
        assert draft.work()
    return done


def _states(draft: ReleaseDraft) -> dict[str, str]:
    return {name: part["state"] for name, part in draft.view()["parts"].items()}


def _part(draft: ReleaseDraft, part: str) -> dict[str, Any]:
    return draft.view()["parts"][part]


def _upload(
    draft: ReleaseDraft,
    config: ConfigManager,
    process: NamedProcess,
    trackers: list[str] | None = None,
    ask: Any = None,
) -> WorkflowResult:
    answers, seen = draft.prepare_upload(trackers)
    result = _workflow(config, process, ask=ask or (lambda _d: False)).resume(
        draft.path, answers, seen_dupes=seen
    )
    draft.after_upload(result.error)
    return result


def test_a_draft_is_worked_out_without_sending_or_renaming(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    assert load_job(draft.path).state is JobState.DRAFT

    assert _work(draft) == [str(part) for part in Part]

    assert draft.state == "ready"
    assert draft.ready
    assert _part(draft, "match")["details"]["title"] == "The Movie"
    assert _part(draft, "review")["details"]["trackers"][0]["name"] == "AITHER"
    assert load_job(draft.path).name == "The Movie (2024)"
    assert not process.uploaded
    assert movie.exists()


def test_a_question_holds_up_only_what_needs_it(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(
        _workflow(config, NamedProcess(), REMAKES), _request(movie)
    )
    assert _work(draft) == ["input", "match", "screenshots"]
    assert draft.state == "needs_input"
    question: Decision = _part(draft, "match")["question"]
    assert question.id == "search_result"

    with pytest.raises(AnswerError):
        draft.change(answers={"search_result": "9"})
    with pytest.raises(AnswerError):
        draft.change(answers={"rename": True})
    draft.change(answers={"search_result": "2"})
    _work(draft)
    assert draft.ready
    assert _part(draft, "match")["details"]["tmdb_id"] == "2"

    # a question that was answered can be answered again
    draft.change(answers={"search_result": "1"})
    _work(draft)
    assert _part(draft, "match")["details"]["tmdb_id"] == "1"


def test_refreshing_the_match_asks_again_but_keeps_the_title(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(
        _workflow(config, NamedProcess(), REMAKES), _request(movie)
    )
    _work(draft)
    draft.change(answers={"search_result": "2"})
    _work(draft)
    LOOKUPS.fetch("kept", lambda: "before")

    draft.redo(Part.MATCH)

    assert LOOKUPS.fetch("kept", lambda: "now") == "now"
    assert "match" in _work(draft)
    assert draft.ready
    assert _part(draft, "match")["details"]["tmdb_id"] == "2"


@pytest.mark.parametrize(
    ("change", "redone"),
    [
        (
            {"tmdb_id": "7"},
            ["match", "episodes", "names", "trackers", "notes", "review"],
        ),
        ({"trackers": ["huno"]}, ["trackers", "notes", "review"]),
        ({"release_notes": "New."}, ["notes", "review"]),
        ({"picks": [1]}, ["screenshots", "review"]),
        ({"image_host": "Disabled"}, ["review"]),
        ({"no_inject": True}, []),
        ({"tracker_uploads": {"AITHER": False}}, []),
        ({"tracker_options": {"AITHER": {"anonymous": True}}}, []),
        ({"trackers": ["aither"]}, []),
    ],
)
def test_a_change_redoes_what_depends_on_it(
    config: ConfigManager, movie: Path, change: dict[str, Any], redone: list[str]
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    seq = draft.seq
    draft.change(change)
    assert _work(draft) == redone
    assert list(draft.view(seq)["parts"]) == redone
    assert draft.ready


def test_a_page_from_before_a_restart_gets_all_of_the_draft(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    for notes in ("One.", "Two.", "Three."):
        draft.change({"release_notes": notes})
        _work(draft)
    seen = draft.seq

    again = ReleaseDraft.open(_workflow(config, NamedProcess()), draft.path)

    assert again.seq > seen
    assert list(again.view(seen)["parts"]) == [str(part) for part in Part]


@pytest.mark.parametrize(
    "change",
    [
        {"path": "x"},
        {"dry_run": True},
        {"screenshot_count": 0},
        {"rename_choices": {"colour": "red"}},
        {"rename_choices": {"quality": "Betamax"}},
        {"rename_choices": {"remux": "yes"}},
        {"tracker_hosts": {"NOPE": "Pixhost"}},
    ],
)
def test_a_change_that_does_not_fit_changes_nothing(
    config: ConfigManager, movie: Path, change: dict[str, Any]
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    before = draft.request
    with pytest.raises(ValueError):
        draft.change({"release_notes": "New.", **change})
    assert draft.request == before
    assert draft.ready


def test_a_rename_is_shown_changed_and_done_on_upload(
    config: ConfigManager, movie: Path
) -> None:
    config.settings.movie.filename_token = (
        "{title_clean} {release_year} {edition} {source}{:opt=-:release_group}"  # noqa: S105
    )
    process = NamedProcess()
    draft = ReleaseDraft.create(
        _workflow(config, process), _request(movie, rename=None)
    )
    draft.change({"rename": True})
    _work(draft)
    names = _part(draft, "names")
    assert names["state"] == "ready", names["problem"]
    first = names["details"]["names"][0]
    assert names["details"]["detected"]["release_group"] == "GRP"

    draft.change({"rename_choices": {"edition": "Extended", "release_group": "NEW"}})
    _work(draft)
    details = _part(draft, "names")["details"]
    name = details["names"][0]
    assert name != first
    assert "Extended" in name and name.endswith("NEW")
    assert details["given"] == ["edition", "release_group"]
    assert details["detected"]["release_group"] == "GRP"
    assert draft.nfo("AITHER")["made"] == name
    assert movie.exists()

    # going back to what was detected leaves nothing of the change behind
    draft.change({"rename_choices": None})
    _work(draft)
    assert _part(draft, "names")["details"]["names"] == [first]

    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    assert not movie.exists()
    assert (movie.parent / f"{first}.mkv").exists()


def test_an_edited_nfo_is_sent_and_marked_when_the_made_one_changes(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    with pytest.raises(DraftError):
        draft.edit_nfo("AITHER", "early")
    _work(draft)
    made = draft.nfo("AITHER")["made"]
    draft.edit_nfo("AITHER", "mine")
    assert draft.ready  # nothing else is worked out again
    assert draft.nfo("AITHER") == {
        "nfo": "mine",
        "made": made,
        "edited": True,
        "outdated": False,
    }

    draft.change({"release_notes": "New audio."})
    _work(draft)
    assert draft.nfo("AITHER")["outdated"]
    assert _part(draft, "review")["details"]["trackers"][0]["outdated"]
    draft.edit_nfo("AITHER", "mine, again")
    assert not draft.nfo("AITHER")["outdated"]

    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert process.edits == {AITHER: "mine, again"}


def test_a_draft_is_carried_on_from_disk(config: ConfigManager, movie: Path) -> None:
    first = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, first), _request(movie))
    _work(draft)
    draft.edit_nfo("AITHER", "mine")

    process = NamedProcess()
    opened = ReleaseDraft.open(_workflow(config, process), draft.path)
    # the duplicates are looked for again; the files are not read again
    assert _work(opened) == ["trackers", "notes", "review"]
    assert process.checks == 1
    assert opened.nfo("AITHER")["nfo"] == "mine"
    assert not opened.nfo("AITHER")["outdated"]
    assert _part(opened, "match")["details"]["title"] == "The Movie"

    result = _upload(opened, config, process)
    assert result.state is JobState.COMPLETE, result.error
    assert process.uploaded == [str(AITHER)]
    assert opened.state == "closed"
    archive = load_job(draft.path)
    assert archive.archived
    assert archive.draft is None
    with pytest.raises(DraftError):
        ReleaseDraft.open(_workflow(config, process), draft.path)


def test_a_draft_waiting_at_a_question_is_carried_on_from_disk(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(
        _workflow(config, NamedProcess(), REMAKES), _request(movie)
    )
    _work(draft)
    opened = ReleaseDraft.open(_workflow(config, NamedProcess(), REMAKES), draft.path)
    assert _work(opened) == []
    opened.change(answers={"search_result": "2"})
    _work(opened)
    assert opened.ready


def test_a_draft_is_not_resumed_as_a_job(config: ConfigManager, movie: Path) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    result = _workflow(config, process, ask=lambda _d: True).resume(draft.path)
    assert result.state is JobState.FAILED
    assert "draft" in (result.error or "")
    assert not process.uploaded
    assert load_job(draft.path).state is JobState.DRAFT


def test_while_uploading_it_cannot_change_and_is_no_draft_on_disk(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    with pytest.raises(DraftError):
        draft.prepare_upload()
    _work(draft)
    draft.prepare_upload()
    for act in (
        lambda: draft.change({"release_notes": "x"}),
        lambda: draft.edit_nfo("AITHER", "x"),
        lambda: draft.redo(Part.MATCH),
        draft.delete,
        draft.prepare_upload,
    ):
        with pytest.raises(DraftError):
            act()
    # a server that dies here must not offer it as one never sent
    assert load_job(draft.path).state is JobState.RUNNING

    draft.cancel_upload()
    assert draft.ready
    assert load_job(draft.path).state is JobState.DRAFT


def test_a_failed_upload_is_a_draft_again(config: ConfigManager, movie: Path) -> None:
    config.settings.movie.filename_token = "{title_clean}{:opt=-:release_group}"  # noqa: S105
    process = NamedProcess(fails=True)
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    draft.change({"rename": True, "token_overrides": {"release_group": "NEW"}})
    _work(draft)
    draft.edit_nfo("AITHER", "mine")

    assert _upload(draft, config, process).state is JobState.FAILED
    assert "image host down" in draft.view()["error"]
    assert load_job(draft.path).state is JobState.DRAFT
    # the files were renamed before it failed
    assert not movie.exists()
    assert draft.request.path.exists()

    _work(draft)
    assert draft.ready, _states(draft)
    assert draft.nfo("AITHER")["nfo"] == "mine"
    process.fails = False
    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert process.uploaded == [str(AITHER)]


def test_a_tracker_with_a_dupe_is_uploaded_only_by_name(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess(dupes=("Other.Release",))
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    assert "screenshots" not in _work(draft)
    assert _part(draft, "trackers")["question"].id == "dupes_found"
    shown = _part(draft, "trackers")["details"]["trackers"][0]
    assert shown["dupes"][0]["name"] == "Other.Release"

    draft.change(answers={"dupes_found": True})
    _work(draft)
    with pytest.raises(AnswerError):
        draft.prepare_upload()
    assert draft.ready
    asked: list[str] = []
    result = _upload(
        draft, config, process, ["AITHER"], lambda d: asked.append(d.id) or False
    )
    assert result.state is JobState.COMPLETE, result.error
    assert process.uploaded == [str(AITHER)]
    assert not asked  # it was seen in the review


def test_no_to_a_dupe_stops_the_work(config: ConfigManager, movie: Path) -> None:
    process = NamedProcess(dupes=("Other.Release",))
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    question = _part(draft, "trackers")["question"]
    assert question.prompt.startswith("Aither may already have this release")

    draft.change(answers={"dupes_found": False})
    assert _work(draft) == ["trackers"]
    assert _states(draft)["screenshots"] == "stale"
    assert "Aither may already" in _part(draft, "trackers")["problem"]
    # nor when it is opened again
    draft = ReleaseDraft.open(_workflow(config, process), draft.path)
    assert _work(draft) == []
    assert draft.state == "error"

    # a yes after all goes on where it stopped
    draft.change(answers={"dupes_found": True})
    assert "screenshots" in _work(draft)
    assert draft.ready


def test_another_tracker_goes_on_after_a_no(config: ConfigManager, movie: Path) -> None:
    process = NamedProcess(dupes=("Other.Release",))
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    draft.change(answers={"dupes_found": False})
    _work(draft)
    process.dupes = []
    draft.change({"trackers": ["HUNO"]})
    assert "screenshots" in _work(draft)
    assert draft.ready, _states(draft)


def test_a_dupe_found_since_the_review_is_asked_about(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    process.dupes = ["Other.Release"]
    asked: list[str] = []
    _upload(draft, config, process, None, lambda d: asked.append(d.id) or False)
    assert asked == ["dupes_found:AITHER"]
    assert not process.uploaded


def test_a_change_during_work_is_worked_out_again(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    made = process.render_release_data

    def render(context: Any, *args: Any) -> Any:
        if draft.request.release_notes is None:
            draft.change({"release_notes": "Late."})
        return made(context, *args)

    process.render_release_data = render  # type: ignore[method-assign]
    draft.redo(Part.REVIEW)
    assert _work(draft) == ["review", "notes", "review"]
    assert draft.nfo("AITHER")["made"].endswith("Late.")


def test_the_log_says_how_long_each_part_took_and_how_it_ended(
    config: ConfigManager,
    movie: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("DEBUG")
    draft = ReleaseDraft.create(
        _workflow(config, NamedProcess()), _request(movie, trackers=("aither",))
    )
    _work(draft)
    assert re.search(r": input started", caplog.text)
    assert re.search(r": input done in \d+\.\d s", caplog.text)
    assert "Reading 1 file(s) from" in caplog.text

    def fails(_run: Run) -> None:
        raise RuntimeError("the share is gone")

    monkeypatch.setattr("nfoforge.core.workflow.draft.identify", fails)
    draft.redo(Part.MATCH)
    _work(draft)
    assert re.search(r"match failed after \d+\.\d s: .*the share is gone", caplog.text)
    assert "Traceback" in caplog.text


def test_a_problem_is_on_its_part_and_redo_tries_again(
    config: ConfigManager, movie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = ReleaseDraft.create(
        _workflow(config, NamedProcess()), _request(movie, trackers=())
    )
    _work(draft)
    assert draft.state == "error"
    assert "No trackers" in _part(draft, "trackers")["problem"]
    assert _states(draft)["screenshots"] == "ready"
    draft.change({"trackers": ["aither"]})
    _work(draft)
    assert draft.ready

    def fails(_run: Run) -> None:
        raise WorkflowError("TMDB is down")

    with monkeypatch.context() as patched:
        patched.setattr("nfoforge.core.workflow.draft.identify", fails)
        draft.redo(Part.MATCH)
        _work(draft)
        assert _part(draft, "match")["problem"] == "TMDB is down"
    draft.redo(Part.MATCH)
    _work(draft)
    assert draft.ready


def test_screenshots_are_kept_with_the_draft_and_picked_again(
    config: ConfigManager,
    movie: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "shots"
    fresh: list[bool] = []

    def shoot(run: Run) -> None:
        fresh.append(run.fresh_screenshots)
        # as the real step does: the picked ones leave the candidates
        restore_candidates(folder)
        candidates = folder / "img_comparison"
        candidates.mkdir(parents=True, exist_ok=True)
        groups = [[candidates / f"{n}.png"] for n in range(1, 4)]
        for (image,) in groups:
            image.write_bytes(image.name.encode())
        picks = [pick - 1 for pick in run.request.picks] or [0, 1]
        run.shots = ScreenshotChoice(folder, groups, [0, 1], picks, False)
        run.context.shared_data.loaded_images = move_to_selected(
            folder, [groups[pick] for pick in picks]
        )

    monkeypatch.setattr("nfoforge.core.workflow.draft.screenshots", shoot)
    monkeypatch.setattr(
        "nfoforge.core.workflow.draft.COMPARISON_DIR_NAME", "img_comparison"
    )
    draft = ReleaseDraft.create(
        _workflow(config, NamedProcess()), _request(movie, no_screenshots=False)
    )
    config.settings.screenshots.enabled = True
    _work(draft)
    assert _part(draft, "screenshots")["details"]["picks"] == [1, 2]
    assert _part(draft, "screenshots")["details"]["made"] > 0

    draft.change({"picks": [3]})
    _work(draft)
    details = _part(draft, "review")["details"]
    assert details["screenshots"] == ["3.png"]
    picked = draft.file("picked", "3.png")
    assert picked is not None and draft.path in picked.parents
    assert draft.file("picked", "1.png") is None  # no longer picked
    assert draft.file("candidates", "1.png") is not None
    assert draft.file("candidates", "../../media/x") is None
    assert draft.file("picked", "../job.json") is None

    draft.redo(Part.SCREENSHOTS)
    _work(draft)
    assert fresh == [False, False, True]
    assert _part(draft, "screenshots")["details"]["picks"] == [1, 2]


def test_deleting_a_draft_leaves_the_release(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    draft.work()
    draft.delete()
    assert not draft.path.exists()
    assert movie.exists()
    assert draft.state == "closed"
    assert not draft.work()


def test_a_draft_needs_something_at_its_path(
    config: ConfigManager, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="nothing at"):
        ReleaseDraft.create(
            _workflow(config, NamedProcess()), _request(tmp_path / "no.mkv")
        )


def test_a_tracker_can_have_its_own_template(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    draft.change({"tracker_templates": {"AITHER": "other"}})
    # the duplicates are not looked for again for it
    assert _work(draft) == ["notes", "review"]
    assert process.nfo_templates == {AITHER: "other"}  # type: ignore[attr-defined]
    with pytest.raises(ValueError):
        draft.change({"tracker_templates": {"NOPE": "other"}})

    process.nfo_templates = {}  # type: ignore[attr-defined]
    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert process.nfo_templates == {AITHER: "other"}  # type: ignore[attr-defined]


def test_screenshots_that_are_online_are_not_uploaded_again(
    config: ConfigManager, movie: Path, tmp_path: Path
) -> None:
    host = ImageHostRef(ImageHost.PIXHOST)

    class Uploads(NamedProcess):
        online: dict[int, ImageUploadData] = {}

        def process_trackers(self, **kwargs: Any) -> None:
            shared = kwargs["context"].shared_data
            self.online = dict(shared.uploaded_images_by_host.get(host, {}))
            if self.fails:
                shared.uploaded_images_by_host[host] = {
                    index: ImageUploadData(f"https://x/{image.stem}", None)
                    for index, image in enumerate(sorted(shared.loaded_images))
                }
            super().process_trackers(**kwargs)

    shots = tmp_path / "own"
    shots.mkdir()
    for name in "bcd":
        (shots / f"{name}.png").write_bytes(name.encode())
    process = Uploads(fails=True)
    request = _request(movie, no_screenshots=False, screenshot_dir=shots)
    draft = ReleaseDraft.create(_workflow(config, process), request)
    _work(draft)
    assert _upload(draft, config, process).state is JobState.FAILED
    assert not process.online

    def links() -> dict[int, str | None]:
        assert _upload(draft, config, process).state is JobState.FAILED
        return {index: image.url for index, image in process.online.items()}

    # what was wrong is put right in the settings, which checks it all again
    draft.redo(Part.MATCH)
    with draft.lock:
        draft._invalidate(Part.SCREENSHOTS, drop_answers=False)
    _work(draft)
    assert links() == {0: "https://x/b", 1: "https://x/c", 2: "https://x/d"}

    # also by a server started since, that reads the files again
    draft = ReleaseDraft.open(_workflow(config, process), draft.path)
    draft.redo(Part.INPUT)
    _work(draft)
    assert links() == {0: "https://x/b", 1: "https://x/c", 2: "https://x/d"}

    # by the picture, not by its place or name
    (shots / "a.png").write_bytes(b"a")
    (shots / "c.png").write_bytes(b"other")
    draft.redo(Part.SCREENSHOTS)
    _work(draft)
    assert links() == {1: "https://x/b", 3: "https://x/d"}


@pytest.mark.parametrize("in_folder", [False, True])
def test_the_rename_of_a_failed_upload_can_be_undone(
    config: ConfigManager, movie: Path, in_folder: bool
) -> None:
    config.settings.movie.filename_token = "{title_clean}{:opt=-:release_group}"  # noqa: S105
    release = movie
    if in_folder:
        release = movie.parent / "Some.Movie.2024"
        release.mkdir()
        movie = movie.rename(release / movie.name)
    process = NamedProcess(fails=True)
    draft = ReleaseDraft.create(_workflow(config, process), _request(release))
    draft.change({"rename": True})
    _work(draft)
    with pytest.raises(DraftError):
        draft.undo_rename()
    assert _upload(draft, config, process).state is JobState.FAILED
    assert not movie.exists()
    renamed = draft.view()["renamed"]
    assert movie.name in [item["from"] for item in renamed]

    # still there for a server started since
    opened = ReleaseDraft.open(_workflow(config, process), draft.path)
    assert opened.view()["renamed"] == renamed
    opened.undo_rename()
    assert movie.exists()
    assert opened.request.path == release
    assert not opened.view()["renamed"]
    _work(opened)
    assert opened.ready, _states(opened)
    assert _part(opened, "review")["details"]["renames"] == renamed


def test_undoing_a_rename_leaves_an_input_plugins_path_alone(
    config: ConfigManager, movie: Path, tmp_path: Path
) -> None:
    """A plugin is given a working folder and releases files from another."""
    work = tmp_path / "working"
    work.mkdir()
    folder = movie.parent

    def prepare(request: InputPrepareRequest) -> None:
        assert request.path == work
        release = next(folder.glob("*.mkv"))
        request.context.media_input.input_path = release
        request.context.media_input.file_list[:] = [release]

    config.settings.general.enable_plugins = True
    config.settings.plugins.wizard_page = "demo"
    config.plugin_manager.register(
        "demo",
        PluginDefinition(display_name="Demo", version="1.0", input_preparer=prepare),
        "test",
    )
    config.settings.movie.filename_token = "{title_clean}{:opt=-:release_group}"  # noqa: S105
    process = NamedProcess(fails=True)
    draft = ReleaseDraft.create(_workflow(config, process), _request(work, rename=True))
    _work(draft)
    assert _upload(draft, config, process).state is JobState.FAILED
    assert not movie.exists()

    draft.undo_rename()
    assert movie.exists()
    assert draft.request.path == work
    _work(draft)
    assert draft.ready, _states(draft)


def test_a_note_kept_for_reuse_redoes_nothing(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    settings = replace(
        config.settings,
        release_notes=replace(config.settings.release_notes, notes={"a": "b"}),
    )
    changed = cast(
        ConfigManager,
        SimpleNamespace(settings=settings, plugin_manager=config.plugin_manager),
    )
    draft.rebase(_workflow(changed, NamedProcess()))
    assert not draft.outdated_by(changed)
    assert _work(draft) == []
    assert draft.ready


def test_the_hosts_are_shown_when_an_nfo_cannot_be_made(
    config: ConfigManager, movie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = NamedProcess()

    def refuse(*_args: object, **_kwargs: object) -> Any:
        raise RuntimeError("No images are available")

    monkeypatch.setattr(process, "render_release_data", refuse)
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    review = _part(draft, "review")
    assert review["state"] == "error"
    assert review["details"]["hosts"] == {"AITHER": "Disabled"}


def test_whether_it_is_uploaded_is_said_for_one_release(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    with pytest.raises(ValueError, match="Not a tracker"):
        draft.change({"tracker_uploads": {"NOPE": False}})
    draft.change({"tracker_uploads": {"AITHER": False}})
    assert draft.ready
    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert process.upload_overrides == {AITHER: False}
    assert config.settings.trackers.aither.upload_enabled


def test_what_an_upload_says_of_itself_is_for_one_release(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    for given in (
        {"NOPE": {"anonymous": True}},
        {"AITHER": {"promo": "PROMO_50"}},
        {"AITHER": {"api_key": "stolen"}},
        {"AITHER": {"anonymous": "yes"}},
    ):
        with pytest.raises(ValueError):
            draft.change({"tracker_options": given})
    draft.approve()
    said = {"AITHER": {"anonymous": True}}
    draft.change({"tracker_options": said})
    assert draft.ready and draft.approved is None
    again = ReleaseDraft.open(_workflow(config, process), draft.path)
    _work(again)
    assert again.request.tracker_options == said
    assert _upload(again, config, process).state is JobState.COMPLETE
    assert process.tracker_options == said
    assert not config.settings.trackers.aither.anonymous


def test_ticking_other_trackers_for_new_uploads_redoes_nothing(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    trackers = config.settings.trackers
    ticked = replace(trackers, huno=replace(trackers.huno, enabled=True))
    changed = SimpleNamespace(
        settings=replace(config.settings, trackers=ticked),
        plugin_manager=config.plugin_manager,
    )
    draft.rebase(_workflow(cast(ConfigManager, changed), NamedProcess()))
    assert _work(draft) == []
    assert draft.ready


def test_a_tracker_that_takes_no_series_is_left_out_of_one(
    config: ConfigManager, pack: Path
) -> None:
    process = NamedProcess()
    known = {"episode_map": {"Unnumbered.mkv": {"season": 1, "episodes": [2]}}}
    draft = _series(config, process, pack, trackers=("aither", "PTP"), **known)
    assert draft.ready, _states(draft)
    details = _part(draft, "trackers")["details"]
    assert [row["name"] for row in details["trackers"]] == ["AITHER"]
    assert details["unsuited"] == [
        {"code": "PTP", "reason": "PassThePopcorn does not take series."}
    ]
    assert draft.request.trackers == ("aither", "PTP")

    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert process.uploaded == [str(AITHER)]


def test_a_series_that_no_picked_tracker_takes_stops(
    config: ConfigManager, pack: Path
) -> None:
    known = {"episode_map": {"Unnumbered.mkv": {"season": 1, "episodes": [2]}}}
    draft = _series(config, NamedProcess(), pack, trackers=("PTP",), **known)
    part = _part(draft, "trackers")
    assert part["state"] == "error"
    assert part["problem"] == "PassThePopcorn does not take series."


def test_another_releases_image_host_only_redoes_the_review(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    trackers = replace(
        config.settings.trackers,
        last_used_image_host={AITHER: ImageHostRef(ImageHost.PIXHOST)},
    )
    changed = cast(
        ConfigManager,
        SimpleNamespace(
            settings=replace(config.settings, trackers=trackers),
            plugin_manager=config.plugin_manager,
        ),
    )
    draft.rebase(_workflow(changed, NamedProcess()))
    assert _work(draft) == ["review"]
    assert draft.ready


def test_the_upload_says_how_each_tracker_is_doing(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    answers, seen = draft.prepare_upload()
    workflow = _workflow(config, process, ask=lambda _d: False)
    workflow.resume(draft.path, answers, seen_dupes=seen)
    events = cast(CollectingSink, workflow.sink).of(TrackerStatus)
    assert {event.tracker for event in events} == {"AITHER"}
    assert events[0].outcome == ""
    assert events[-1].outcome == "uploaded"


def test_what_was_typed_for_a_template_outlives_a_new_match(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    tokens = ["prompt_thanks"]
    process.unresolved_prompt_tokens = (  # type: ignore[method-assign]
        lambda _trackers, answered: [t for t in tokens if t not in answered]
    )
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    question = _part(draft, "notes")["question"]
    draft.change(answers={question.id: {"prompt_thanks": "everyone"}})
    _work(draft)
    assert draft.ready

    draft.redo(Part.MATCH)
    _work(draft)
    assert draft.ready
    given = _part(draft, "notes")["details"]["prompt_tokens"]
    assert given["prompt_thanks"] == "everyone"

    # and a template's new one is asked for, though the question's id is the same
    tokens.append("prompt_more")
    draft.redo(Part.NOTES)
    _work(draft)
    assert _part(draft, "notes")["state"] == "needs_input"


# --------------------------------------------------------------------------
# a series
# --------------------------------------------------------------------------
FIRST = "The.Movie.S01E01.1080p.WEB-DL-GRP.mkv"


class OrdersSearch(SeriesSearch):
    """A show whose DVD ordering swaps its two episodes."""

    async def parse_other_ids(self, *args: object) -> dict[str, Any]:
        found = await super().parse_other_ids(*args)
        found["tvdb_data"]["result"]["episodes_by_type"][2] = {
            "type": "dvd",
            "type_name": "DVD Order",
            "episodes": [
                {"seasonNumber": 1, "number": 1, "name": "Second"},
                {"seasonNumber": 1, "number": 2, "name": "Pilot"},
                {"seasonNumber": 1, "number": 3, "name": "Extra"},
            ],
        }
        return found


def _series(
    config: ConfigManager, process: NamedProcess, pack: Path, **request: Any
) -> ReleaseDraft:
    workflow = _workflow(config, process)
    workflow.search_backend = cast(Any, OrdersSearch({"9": _series_row()}))
    draft = ReleaseDraft.create(workflow, _request(pack, tmdb_id="9", **request))
    _work(draft)
    return draft


def _rows(draft: ReleaseDraft) -> dict[str, dict[str, Any]]:
    return {row["file"]: row for row in _part(draft, "episodes")["details"]["files"]}


def test_a_file_with_no_episode_is_shown_and_given_one(
    config: ConfigManager, pack: Path
) -> None:
    draft = _series(config, NamedProcess(), pack)
    assert _part(draft, "episodes")["state"] == "needs_input"
    rows = _rows(draft)
    assert (rows[FIRST]["name"], rows[FIRST]["problem"]) == ("Pilot", "")
    assert rows["Unnumbered.mkv"]["problem"] == "unmatched"

    draft.change({"episode_map": {"Unnumbered.mkv": {"season": 1, "episodes": "2"}}})
    _work(draft)
    assert draft.ready, _states(draft)
    row = _rows(draft)["Unnumbered.mkv"]
    assert (row["episodes"], row["name"], row["problem"]) == ([2], "Second", "")

    # taking it back asks again
    draft.change({"episode_map": None})
    _work(draft)
    assert _part(draft, "episodes")["state"] == "needs_input"

    # the question's own answer is kept in the same place
    draft.change(answers={"episode_mapping": {"Unnumbered.mkv": "S01E02"}})
    _work(draft)
    assert draft.ready
    assert draft.request.episode_map == {
        "Unnumbered.mkv": {"season": 1, "episodes": [2]}
    }


def test_how_alike_a_title_has_to_be_is_changed(
    config: ConfigManager, pack: Path
) -> None:
    (pack / "Unnumbered.mkv").rename(pack / "The.Movie.S01.Secand.1080p.mkv")
    draft = _series(config, NamedProcess(), pack)
    assert draft.ready, _states(draft)
    assert _part(draft, "episodes")["details"]["title_match"] == 75
    row = _rows(draft)["The.Movie.S01.Secand.1080p.mkv"]
    assert (row["episodes"], row["problem"]) == ([2], "guessed")

    for alike in (0, 95):
        draft.change({"title_match": alike})
        _work(draft)
        part = _part(draft, "episodes")
        assert (part["state"], part["details"]["title_match"]) == ("needs_input", alike)
    draft.change({"title_match": None})
    _work(draft)
    assert draft.ready
    with pytest.raises(ValueError):
        draft.change({"title_match": 101})


def test_a_my_anime_list_id_is_typed(config: ConfigManager, movie: Path) -> None:
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    assert not _part(draft, "match")["details"]["mal_id"]
    draft.change({"mal_id": "https://myanimelist.net/anime/5114/Some_Title"})
    assert draft.request.mal_id == "5114"
    _work(draft)
    assert _part(draft, "match")["details"]["mal_id"] == "5114"
    with pytest.raises(ValueError):
        draft.change({"mal_id": "tt123"})
    draft.change({"mal_id": None})
    _work(draft)
    assert not _part(draft, "match")["details"]["mal_id"]


def test_two_files_cannot_be_one_episode(config: ConfigManager, pack: Path) -> None:
    draft = _series(config, NamedProcess(), pack)
    draft.change({"episode_map": {"Unnumbered.mkv": {"season": 1, "episodes": "1-2"}}})
    _work(draft)
    part = _part(draft, "episodes")
    assert part["state"] == "error"
    assert "S01E01" in part["problem"] and "Unnumbered.mkv" in part["problem"]
    assert {row["problem"] for row in _rows(draft).values()} == {"shared"}


def test_another_ordering_names_other_episodes(
    config: ConfigManager, pack: Path
) -> None:
    given = {"Unnumbered.mkv": {"season": 1, "episodes": [2]}}
    draft = _series(config, NamedProcess(), pack, episode_map=given)
    details = _part(draft, "episodes")["details"]
    assert (details["order"], details["format"]) == ("1", "STANDARD")
    assert [order["value"] for order in details["orders"]] == ["1", "2"]
    assert len(draft.tvdb_episodes()) == 2

    draft.change({"episode_order": "2"})
    _work(draft)
    details = _part(draft, "episodes")["details"]
    assert (details["order"], details["format"]) == ("2", "DVD")
    assert [row["name"] for row in _rows(draft).values()] == ["Second", "Pilot"]
    opened = ReleaseDraft.open(_workflow(config, NamedProcess()), draft.path)
    assert opened.tvdb_episodes()[2]["name"] == "Extra"

    draft.change({"episode_format": "STANDARD"})
    _work(draft)
    assert _part(draft, "episodes")["details"]["format"] == "STANDARD"

    # another show's numbering says nothing about this one's
    draft.change({"tmdb_id": "10"})
    assert (draft.request.episode_order, draft.request.episode_map) == (None, {})


def test_an_episodes_title_and_claims_reach_its_name_and_survive_a_failed_upload(
    config: ConfigManager, pack: Path
) -> None:
    config.settings.series.standard_episode_token = (
        "S{season_number|zfill(2)}E{episode_number|zfill(2)} {episode_title}"  # noqa: S105
        " {edition} {re_release}"
    )
    config.settings.series.season_folder_token = "The Show S{season_number|zfill(2)}"  # noqa: S105
    process = NamedProcess(fails=True)
    draft = _series(config, process, pack, rename=True)
    draft.change(
        {
            "episode_map": {
                "Unnumbered.mkv": {"season": 1, "episodes": [2], "title": "Mine"}
            },
            "episode_claims": {"Unnumbered.mkv": {"re_release": "REPACK"}},
        }
    )
    _work(draft)
    assert draft.ready, _part(draft, "names")["problem"]
    names = _part(draft, "names")["details"]
    assert [row["claims"].get("re_release") for row in names["episodes"]] == [
        None,
        "REPACK",
    ]
    new = {item["from"]: item["to"] for item in names["renames"]}
    assert "Mine" in new["Unnumbered.mkv"] and "REPACK" in new["Unnumbered.mkv"]
    assert "REPACK" not in new[FIRST]

    assert _upload(draft, config, process).state is JobState.FAILED
    assert set(draft.request.episode_map) == {new["Unnumbered.mkv"]}
    _work(draft)
    assert draft.ready, _states(draft)
    assert _rows(draft)[new["Unnumbered.mkv"]]["episodes"] == [2]

    draft.undo_rename()
    assert set(draft.request.episode_map) == {"Unnumbered.mkv"}
    assert set(draft.request.episode_claims) == {"Unnumbered.mkv"}
    _work(draft)
    assert draft.ready, _states(draft)
    assert _part(draft, "names")["details"]["renames"] == names["renames"]


def test_what_is_set_for_a_lone_episode_is_in_its_name(
    config: ConfigManager, pack: Path
) -> None:
    config.settings.series.standard_episode_token = "{title_clean} {edition}"  # noqa: S105
    config.settings.series.season_folder_token = "The Show S{season_number|zfill(2)}"  # noqa: S105
    draft = _series(config, NamedProcess(), pack / FIRST, rename=True)
    draft.change({"rename_choices": {"edition": "Extended"}})
    _work(draft)
    assert "Extended" in _part(draft, "names")["details"]["renames"][-1]["to"]


@pytest.mark.parametrize(
    "edit",
    [
        {"season": 1},
        {"episodes": "2"},
        {"season": 1, "episodes": "two"},
        {"season": -1, "episodes": [1]},
        {"season": 1, "episodes": [True]},
        {"title": 3},
        {"colour": "red"},
    ],
)
def test_an_episode_that_does_not_fit_is_refused(edit: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        checked_episode_map({"a.mkv": edit})


def test_files_with_one_name_are_told_apart_by_their_folders() -> None:
    files = [Path("Show/S1/01.mkv"), Path("Show/S2/01.mkv"), Path("Show/S2/02.mkv")]
    assert list(file_labels(files).values()) == ["S1/01.mkv", "S2/01.mkv", "02.mkv"]


# --------------------------------------------------------------------------
# approved now, uploaded later
# --------------------------------------------------------------------------
def test_an_approval_holds_until_something_changes(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    with pytest.raises(DraftError):
        draft.approve()
    _work(draft)
    for change in (
        lambda: draft.change({"release_notes": "New."}),
        lambda: draft.edit_nfo("AITHER", "mine"),
        lambda: draft.redo(Part.NOTES),
        draft.take_back,
    ):
        draft.approve()
        assert draft.view()["approved"] == ["AITHER"]
        change()
        assert draft.approved is None
        _work(draft)
        assert draft.view()["error"] is None

    # a server that starts again checks it again, and it still holds
    draft.approve()
    again = ReleaseDraft.open(_workflow(config, process), draft.path)
    _work(again)
    assert again.approved == ["AITHER"]

    # unless something came of it
    process.dupes = ["Other.Release"]
    again = ReleaseDraft.open(_workflow(config, process), draft.path)
    _work(again)
    assert again.approved is None
    assert "approve it again" in again.view()["error"]


def test_nobody_is_asked_during_an_approved_upload(
    config: ConfigManager, movie: Path
) -> None:
    process = NamedProcess()
    draft = ReleaseDraft.create(_workflow(config, process), _request(movie))
    _work(draft)
    draft.approve()
    process.dupes = ["Other.Release"]
    answers, seen = draft.prepare_upload(draft.approved, attended=False)
    result = _workflow(config, process, ask=lambda _d: pytest.fail("asked")).resume(
        draft.path, answers, seen_dupes=seen
    )
    draft.after_upload(result.error)
    assert result.state is JobState.FAILED
    assert not process.uploaded
    assert draft.approved is None
    assert draft.request.mode is AutomationMode.INTERACTIVE
    assert "may already have" in draft.view()["error"]


def test_with_the_review_off_it_is_approved_once_ready(
    config: ConfigManager, movie: Path
) -> None:
    def start(process: NamedProcess, **request: Any) -> ReleaseDraft:
        flow = _workflow(config, process, REMAKES)
        return ReleaseDraft.create(flow, _request(movie, review=False, **request))

    # the answer to its question only helps it on
    draft = start(NamedProcess())
    _work(draft)
    assert not draft.approve_itself()
    draft.change(answers={"search_result": "2"})
    _work(draft)
    assert draft.view()["by_itself"]
    assert draft.approve_itself()
    assert draft.approved == ["AITHER"]
    assert not draft.approve_itself()

    # a change means somebody is looking
    draft = start(NamedProcess(), tmdb_id="2")
    draft.change({"release_notes": "x"})
    _work(draft)
    assert not draft.approve_itself()

    # and so does a possible duplicate
    draft = start(NamedProcess(dupes=("Other.Release",)), tmdb_id="2")
    _work(draft)
    if not draft.ready:  # asked whether to go on with every tracker doubtful
        draft.change(answers={"dupes_found": True})
        _work(draft)
    assert draft.ready
    assert not draft.approve_itself()
    assert draft.approved is None
    assert not draft.by_itself
