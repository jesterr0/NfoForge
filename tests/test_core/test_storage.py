"""Clearing the working folder: what is old goes, what is needed stays."""

import json
import os
from pathlib import Path
import time
from types import SimpleNamespace
from typing import Any

import pytest

from nfoforge.core import storage
from nfoforge.core.storage import StorageError, clear, usage

DAY = 24 * 60 * 60


def _age(path: Path, days: float) -> None:
    then = time.time() - days * DAY
    for item in (*path.rglob("*"), path):
        os.utime(item, (then, then))


def _run(folder: Path, name: str, days: float) -> Path:
    run = folder / "processing" / name
    (run / "images").mkdir(parents=True)
    (run / "images" / "1.png").write_bytes(b"x" * 100)
    _age(run, days)
    return run


def _job(folder: Path, name: str, days: float, **document: Any) -> Path:
    job = folder / "jobs" / name
    job.mkdir(parents=True)
    whole = {"job_id": name, "name": name, "schema_version": 1, "context": {}}
    (job / "job.json").write_text(json.dumps(whole | document), encoding="utf-8")
    _age(job, days)
    return job


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "work"


@pytest.fixture
def config(tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(
        storage,
        "load_job",
        lambda path: SimpleNamespace(
            uncertain_trackers=json.loads(
                (path / "job.json").read_text(encoding="utf-8")
            ).get("uncertain_trackers", [])
        ),
    )
    return SimpleNamespace(
        settings=SimpleNamespace(general=SimpleNamespace(working_dir=folder)),
        paths=SimpleNamespace(state_root=tmp_path / "data"),
    )


def test_only_what_is_old_goes(config: Any, folder: Path) -> None:
    old, new = _run(folder, "old", 40), _run(folder, "new", 2)
    found = usage(config, 30)
    assert (len(found.generated.items), found.old_generated.items) == (2, [old])
    assert old.exists()  # looking deletes nothing

    cleared = clear(config, 30)
    assert (cleared.items, cleared.size, cleared.problems) == (1, 100, [])
    assert not old.exists()
    assert new.exists()


def test_a_new_file_keeps_its_old_folder(config: Any, folder: Path) -> None:
    run = _run(folder, "old", 40)
    os.utime(run / "images" / "1.png")
    clear(config, 30)
    assert run.exists()


@pytest.mark.parametrize("state", ["draft", "waiting_for_input", "failed", "running"])
def test_what_an_unfinished_release_names_stays(
    config: Any, folder: Path, state: str
) -> None:
    needed, free = _run(folder, "needed", 90), _run(folder, "needed too", 90)
    image = str(needed / "images" / "1.png")
    _job(folder, "a", 90, state=state, context={"shared": {"images": [image]}})
    assert usage(config, 30).in_use == 1
    clear(config, 30, finished=True)
    assert needed.exists()
    assert not free.exists()  # a name that starts alike is another folder
    assert (folder / "jobs" / "a").exists()


def test_a_release_that_cannot_be_read_stops_it(config: Any, folder: Path) -> None:
    run = _run(folder, "old", 90)
    (_job(folder, "a", 90) / "job.json").write_text("{", encoding="utf-8")
    with pytest.raises(StorageError, match="can't be read"):
        clear(config, 30)
    assert run.exists()


def test_finished_releases_go_only_when_asked(config: Any, folder: Path) -> None:
    old = _job(folder, "old", 40, state="complete")
    busy = _job(folder, "busy", 40, state="complete")
    unsure = _job(folder, "unsure", 40, state="complete", uncertain_trackers=["ATH"])
    new = _job(folder, "new", 1, state="complete")
    clear(config, 30)
    assert old.exists()
    clear(config, 30, finished=True, idle=lambda name: name != "busy")
    assert not old.exists()
    assert busy.exists() and unsure.exists() and new.exists()


def test_today_is_never_cleared(config: Any) -> None:
    with pytest.raises(ValueError, match="1 day"):
        usage(config, 0)
