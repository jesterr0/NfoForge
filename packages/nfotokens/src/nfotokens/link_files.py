"""Giving a release its new names as hard links, so its files stay as they are.

A hard link is a second name for the same data: it takes no space, and either
name can be deleted without touching the other. Only a plan with a
`link_folder` is carried out this way.
"""

from __future__ import annotations

from collections.abc import Iterable
import os
from pathlib import Path
import traceback

from nfotokens.log import LOG
from nfotokens.rename_files import MAX_NAME_LENGTH, RenamePlan, RenameResult


def _links(plan: RenamePlan) -> dict[Path, Path]:
    """Every file of the release and the link it gets."""
    if plan.input_path is None:
        raise ValueError("There is no release to link")
    if plan.input_path.is_dir():
        # the torrent is made of the whole folder, so all of it is linked
        files = sorted(path for path in plan.input_path.rglob("*") if path.is_file())
    else:
        files = [plan.input_path]
    if not files:
        raise FileNotFoundError(f"There are no files in {plan.input_path}")
    return {path: plan.final_path(path) for path in files}


def _check(plan: RenamePlan) -> dict[Path, Path]:
    links = _links(plan)
    folder = plan.link_folder
    if folder is None:
        raise ValueError("No folder was given for the hard links")
    if not folder.is_dir():
        raise FileNotFoundError(f"The folder for hard links does not exist: {folder}")
    seen: dict[str, Path] = {}
    for source, link in links.items():
        if not source.is_file():
            raise FileNotFoundError(f"Source file does not exist: {source}")
        if source.stat().st_dev != folder.stat().st_dev:
            raise ValueError(
                "Hard links only work on one drive or share, and the release is on "
                f"another one than the folder for them: {source} -> {folder}"
            )
        if any(len(part.encode("utf-8")) > MAX_NAME_LENGTH for part in link.parts):
            raise ValueError(f"The new name is too long: {link.name}")
        key = os.path.normcase(link)
        if key in seen:
            raise FileExistsError(f"Two files would get the same name: {link}")
        seen[key] = link
        # one left by an earlier try is as good as a new one
        if link.exists() and not link.samefile(source):
            raise FileExistsError(f"Another file has this name already: {link}")
    return links


def link_problem(plan: RenamePlan) -> str | None:
    """Why the links could not be made right now, if they could not."""
    try:
        _check(plan)
    except (OSError, ValueError) as error:
        return str(error)
    return None


def _remove(made: list[Path], links: Iterable[Path], folder: Path) -> None:
    """Take away the links that were `made`, and what folders `links` had that
    are empty now."""
    for link in made:
        link.unlink(missing_ok=True)
    # then the folders that held nothing else, but never the one given
    parents = {
        parent for link in links for parent in link.parents if folder in parent.parents
    }
    for parent in sorted(parents, key=lambda path: len(path.parts), reverse=True):
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()


def link_release(plan: RenamePlan) -> RenameResult:
    """Make the plan's links; all of them, or none."""
    links: dict[Path, Path] = {}
    made: list[Path] = []
    folder = plan.link_folder
    try:
        links = _check(plan)
        for source, link in links.items():
            if link.exists():
                continue
            link.parent.mkdir(parents=True, exist_ok=True)
            os.link(source, link)
            made.append(link)
    except (OSError, ValueError) as error:
        LOG.error(f"Hard links could not be made:\n{traceback.format_exc()}")
        if folder is not None:
            _remove(made, links.values(), folder)
        return RenameResult(
            success=False,
            path_mapping={},
            updated_input_path=plan.input_path,
            message=f"Could not make the hard links: {error}",
        )
    return RenameResult(
        success=True,
        path_mapping=links,
        updated_input_path=plan.input_path and plan.final_path(plan.input_path),
    )


def unlink_release(plan: RenamePlan) -> None:
    """Take the plan's links away again. A link is only removed while the file
    it was made from is there and is the same one."""
    if plan.link_folder is None:
        return
    try:
        links = _links(plan)
    except (OSError, ValueError):
        return
    _remove(
        [
            link
            for source, link in links.items()
            if link != source and link.exists() and link.samefile(source)
        ],
        links.values(),
        plan.link_folder,
    )
