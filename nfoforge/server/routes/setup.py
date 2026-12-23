"""Setting NfoForge up from the page: what `nfoforge setup` does, for whoever
started it from an icon or a container and has no command line at hand."""

from __future__ import annotations

import io
from pathlib import Path
import threading
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from nfoforge.cli.app import CliError
from nfoforge.cli.setup import SetupOptions, run_setup, setup_needed
from nfoforge.config.paths import data_location_problems, default_paths

router = APIRouter(prefix="/api")

_running = threading.Lock()


class SetupRequest(BaseModel):
    import_from: str = ""
    """The folder of a previous installation; empty starts fresh."""


@router.post("/setup")
def setup(body: SetupRequest) -> dict[str, Any]:
    """Create the first profile, or bring what an older NfoForge left up to
    date. Refused when there is nothing to do."""
    if problems := data_location_problems():
        raise HTTPException(409, "; ".join(problems))
    with _running:
        paths = default_paths()
        if not setup_needed(paths):
            raise HTTPException(409, "NfoForge is set up already")
        said = io.StringIO()
        chosen = body.import_from.strip()
        try:
            run_setup(
                SetupOptions(
                    import_from=Path(chosen) if chosen else None, no_import=not chosen
                ),
                paths,
                said,
                None,
            )
        except CliError as error:
            raise HTTPException(422, str(error)) from None
        return {"said": said.getvalue(), "needed": setup_needed(paths)}
