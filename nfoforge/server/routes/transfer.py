"""A backup of the profiles to download, and bringing one back.

The rules are `nfoforge.config.transfer`'s: what goes in, what is refused, and
that nothing is replaced without a copy being kept. A backup can hold every
credential, which the page never shows otherwise, so from another device both
ways ask for a login to be set.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
import tempfile
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.config.transfer import (
    MAX_BUNDLE_BYTES,
    BundleContents,
    ImportPlan,
    NameConflict,
    TransferError,
    apply_import,
    available_profiles,
    export_bundle,
    plan_import,
    read_bundle,
    render_import_summary,
)
from nfoforge.server.routes.plugins import Changing

router = APIRouter(prefix="/api/backup", dependencies=[Changing])


class Wanted(BaseModel):
    credentials: bool = False


@router.post("")
def export(body: Wanted) -> Response:
    """Every profile and template as a ZIP."""
    paths = default_paths()
    with tempfile.TemporaryDirectory(prefix="nfoforge-backup-") as folder:
        try:
            outcome = export_bundle(
                paths,
                available_profiles(paths),
                Path(folder) / "backup.zip",
                body.credentials,
                everything=True,
            )
        except TransferError as error:
            raise HTTPException(409, str(error)) from None
        data = outcome.archive.read_bytes()
    name = f"nfoforge-backup-{datetime.now():%Y-%m-%d}.zip"
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


def _as_dict(contents: BundleContents, plan: ImportPlan) -> dict[str, Any]:
    return {
        "made_by": contents.manifest.app_version,
        "created": contents.manifest.created,
        "credentials": contents.manifest.credentials_included,
        "entries": [
            {
                "kind": entry.kind.value,
                "name": entry.source_name,
                "becomes": entry.destination_name,
                "what": entry.disposition.name.lower(),
            }
            for entry in plan.entries
        ],
    }


def _bring_back(archive: Path, policy: NameConflict, apply: bool) -> dict[str, Any]:
    paths = default_paths()
    try:
        contents = read_bundle(archive)
        plan = plan_import(paths, contents, policy)
        if not apply:
            return _as_dict(contents, plan)
        outcome = apply_import(paths, contents, plan, ConfigManager.validator())
    except TransferError as error:
        raise HTTPException(422, str(error)) from None
    return {"said": render_import_summary(outcome)}


@router.post("/restore")
async def restore(
    request: Request, conflict: str = "keep_both", apply: bool = False
) -> dict[str, Any]:
    """The request's body is the ZIP. Says what bringing it back would do; with
    `apply`, does it."""
    try:
        policy = NameConflict[conflict.upper()]
    except KeyError:
        raise HTTPException(422, "conflict: keep_both, skip or replace") from None
    if apply and request.app.state.runs.busy():
        raise HTTPException(409, "Wait until the upload that is going on has ended")
    with tempfile.TemporaryDirectory(prefix="nfoforge-restore-") as folder:
        archive = Path(folder) / "backup.zip"
        size = 0
        with open(archive, "wb") as sink:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BUNDLE_BYTES:
                    raise HTTPException(413, "The file is larger than a backup may be")
                sink.write(chunk)
        return await asyncio.to_thread(_bring_back, archive, policy, apply)
