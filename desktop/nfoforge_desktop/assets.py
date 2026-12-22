"""The desktop app's own fonts and pictures."""

from pathlib import Path

from nfoforge.backend.utils.working_dir import IS_FROZEN, asset_root


def desktop_assets() -> Path:
    """`desktop/assets`; the release has it in with the rest (`build.py`)."""
    return asset_root() if IS_FROZEN else Path(__file__).parents[1] / "assets"
