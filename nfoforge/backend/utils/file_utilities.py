from datetime import datetime
from pathlib import Path


def release_stem(path: Path, is_directory: bool | None = None) -> str:
    """Name a run's artifacts (.torrent/.nfo) after the release.

    `Path.stem` is only correct for a single file. A season pack is a directory
    whose dotted name has no extension, so `.stem` treats the trailing segment
    as one and drops it -- "Show.S01.1080p.BluRay.x264-Group" becomes
    "Show.S01.1080p.BluRay", silently losing the codec and release group from
    every artifact named after it.
    """
    if is_directory is None:
        is_directory = path.is_dir()
    return path.name if is_directory else path.stem


def generate_unique_date_name(
    file_name: str, max_len: int = 25, date_format: str = "%m.%d.%Y_%I.%M.%S"
) -> str:
    """Generate unique names based on file name and current date"""
    return f"{file_name[: max_len + 1]}_{datetime.now().strftime(date_format)}"


def file_bytes_to_str(size: float) -> str:
    """Return size as a string"""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} PB"


def get_dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
