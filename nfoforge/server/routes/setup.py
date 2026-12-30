"""Setting NfoForge up from the page: what `nfoforge setup` does, for whoever
started it from an icon or a container and has no command line at hand."""

from __future__ import annotations

import errno
import io
from pathlib import Path
import threading
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from nfoforge.cli.app import CliError
from nfoforge.cli.setup import SetupOptions, run_setup, setup_needed
from nfoforge.config.paths import data_location_problems, default_paths
from nfoforge.logger.nfo_forge_logger import LOG

router = APIRouter(prefix="/api")

_running = threading.Lock()


class SetupRequest(BaseModel):
    import_from: str = ""
    """The folder of a previous installation; empty starts fresh."""


def _permission_error(error: BaseException | None) -> OSError | None:
    while error is not None:
        if isinstance(error, PermissionError) or (
            isinstance(error, OSError) and error.errno == errno.EROFS
        ):
            return error
        error = error.__cause__
    return None


@router.post("/setup")
def setup(body: SetupRequest) -> dict[str, Any]:
    """Create the first profile, or bring what an older NfoForge left up to
    date. Refused when there is nothing to do."""
    if problems := data_location_problems():
        raise HTTPException(409, "; ".join(problems))
    with _running:
        paths = default_paths()
        said = io.StringIO()
        chosen = body.import_from.strip()
        try:
            if not setup_needed(paths):
                raise HTTPException(409, "NfoForge is set up already")
            run_setup(
                SetupOptions(
                    import_from=Path(chosen) if chosen else None, no_import=not chosen
                ),
                paths,
                said,
                None,
            )
            return {"said": said.getvalue(), "needed": setup_needed(paths)}
        except (CliError, OSError) as error:
            if denied := _permission_error(error):
                affected = denied.filename or paths.state_root
                LOG.error(
                    LOG.LOG_SOURCE.BE, f"Setup access failed at {affected}. {denied!r}"
                )
                raise HTTPException(
                    409,
                    f"Setup could not access {affected}. Give the account running "
                    "NfoForge access to that path and retry setup. For Docker, mount "
                    "/config read-write and check PUID and PGID or --user.",
                ) from None
            if isinstance(error, CliError):
                raise HTTPException(422, str(error)) from None
            raise
