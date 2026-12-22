"""What the working folder takes up, and clearing it (`nfoforge.core.storage`)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from nfoforge.core.listings import JobAmbiguous, JobNotFound
from nfoforge.core.storage import DEFAULT_DAYS, Pile, StorageError, clear, usage
from nfoforge.core.workflow.draft import DraftError
from nfoforge.server.routes.drafts import drafts_of
from nfoforge.server.routes.profiles import _config

router = APIRouter(prefix="/api/profiles/{name}/storage")

MAX_DAYS = 3650


def _pile(pile: Pile) -> dict[str, int]:
    return {"count": len(pile.items), "size": pile.size}


@router.get("")
def show(
    request: Request,
    name: str,
    days: Annotated[int, Query(ge=1, le=MAX_DAYS)] = DEFAULT_DAYS,
) -> dict[str, Any]:
    try:
        found = usage(_config(request, name), days)
    except StorageError as error:
        raise HTTPException(409, str(error)) from None
    return {
        "folder": str(found.folder),
        "generated": _pile(found.generated),
        "old_generated": _pile(found.old_generated),
        "in_use": found.in_use,
        "finished": _pile(found.finished),
        "old_finished": _pile(found.old_finished),
    }


class Wanted(BaseModel):
    days: int = Field(ge=1, le=MAX_DAYS)
    finished: bool = False


@router.post("/clear")
def clear_old(request: Request, name: str, body: Wanted) -> dict[str, Any]:
    config = _config(request, name)
    runs, drafts = request.app.state.runs, drafts_of(request)

    def idle(job: str) -> bool:
        try:
            drafts.idle_job(config, job)
        except (DraftError, JobNotFound, JobAmbiguous):
            return False
        return True

    if runs.busy():
        raise HTTPException(409, "Wait until the upload that is going on has ended")
    # no draft is worked on meanwhile
    with runs.gate:
        try:
            cleared = clear(config, body.days, finished=body.finished, idle=idle)
        except StorageError as error:
            raise HTTPException(409, str(error)) from None
    return {
        "items": cleared.items,
        "size": cleared.size,
        "problems": cleared.problems,
    }
