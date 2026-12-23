"""The log files, read for showing to somebody, and a report for a bug.

Credentials are taken out twice. `scrub_secrets` knows what they look like in an
address or a payload, and has been over each line as it was written; here every
credential the profiles hold is also looked for as it is, wherever it stands.
The home folder goes too, as it usually has the user's name.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
import json
from pathlib import Path
import platform
import re
import tomllib
from typing import Any

from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import AppPaths
from nfoforge.core.config_check import check_profile
from nfoforge.core.listings import plugin_rows
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.utils.secret_redaction import CREDENTIAL_FIELD_NAMES, scrub_secrets
from nfoforge.version import __version__, program_name

SHOWN_BYTES = 512 * 1024
"""How much of a log's end is shown; a whole one can be 10 MB."""

REPORT_LINES = 300

_SHORTEST_SECRET = 6
"""Anything shorter would be found inside ordinary words."""

_LOG_NAME = re.compile(r".+\.log(?:\.\d+)?")


@dataclass(frozen=True, slots=True)
class LogFile:
    name: str
    size: int
    changed: float
    """When it was last written to, in seconds since 1970."""
    current: bool
    """The one this NfoForge is writing."""


def log_files(folder: Path) -> list[LogFile]:
    """The logs in `folder`, the newest first."""
    found = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    for path in entries:
        if not _LOG_NAME.fullmatch(path.name):
            continue
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
        except OSError:
            continue  # tidied away meanwhile
        found.append(
            LogFile(path.name, stat.st_size, stat.st_mtime, path == LOG.log_file)
        )
    return sorted(found, key=lambda log: (log.current, log.changed), reverse=True)


def clean_up_old_logs(paths: AppPaths) -> None:
    """Remove the logs of old runs, as "Log files to keep" says.

    The profiles share one folder of logs, so the one that keeps the most
    decides. Nothing is removed while a profile cannot be read, as it may be
    that one, nor when this run logs outside the data folder it uses.
    """
    if LOG.log_file.parent != paths.logs:
        return
    totals = []
    for path in paths.user_configs.glob("*.toml"):
        try:
            with open(path, "rb") as file:
                totals.append(int(tomllib.load(file)["general"]["log_total"]))
        except (OSError, ValueError, KeyError, TypeError):
            return
    if totals:
        LOG.clean_up_logs(max(totals))


def read_log(folder: Path, name: str, limit: int | None = SHOWN_BYTES) -> str:
    """The end of the log `name`, whole lines only; all of it without a `limit`.
    LookupError when there is no such log."""
    if name not in {log.name for log in log_files(folder)}:
        raise LookupError(name)
    with open(folder / name, "rb") as file:
        size = file.seek(0, 2)
        start = max(0, size - limit) if limit is not None else 0
        file.seek(start)
        data = file.read()
    if start:
        data = data.partition(b"\n")[2]
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


class Redactor:
    """Takes the credentials of every profile, and the home folder, out of text."""

    def __init__(self, paths: AppPaths, home: Path | None = None) -> None:
        secrets: set[str] = set()
        for document in _documents(paths):
            secrets.update(_credentials(document))
        # the longest first, as one can hold another
        texts = sorted(secrets, key=len, reverse=True)
        self._secrets = re.compile("|".join(map(re.escape, texts))) if texts else None
        folder = str(home or Path.home())
        # as it is, as a Python or JSON string has it, and with slashes
        spellings = {folder, folder.replace("\\", "\\\\"), folder.replace("\\", "/")}
        self._home = re.compile(
            "|".join(re.escape(text) for text in sorted(spellings, key=len)[::-1]),
            re.IGNORECASE,
        )
        self._has_home = len(folder) > len(Path(folder).anchor)

    def __call__(self, text: str) -> str:
        if self._secrets is not None:
            text = self._secrets.sub("[redacted]", text)
        text = scrub_secrets(text)
        return self._home.sub("~", text) if self._has_home else text


def _documents(paths: AppPaths) -> Iterator[Any]:
    """The files that hold credentials. One that cannot be read holds none that
    could be known."""
    for path in (
        *paths.user_configs.glob("*.toml"),
        *paths.plugin_configs.glob("*.json"),
        *paths.config_dir.glob("*.json"),
    ):
        try:
            text = path.read_text(encoding="utf-8")
            yield tomllib.loads(text) if path.suffix == ".toml" else json.loads(text)
        except (OSError, ValueError):
            continue


def _credentials(value: Any, *, secret: bool = False) -> Iterator[str]:
    if isinstance(value, Mapping):
        for key, child in value.items():
            yield from _credentials(
                child, secret=str(key).casefold() in CREDENTIAL_FIELD_NAMES
            )
    elif isinstance(value, list):
        for child in value:
            yield from _credentials(child, secret=secret)
    elif secret and isinstance(value, str) and len(value.strip()) >= _SHORTEST_SECRET:
        yield value.strip()


def report(config: ConfigManager, how: Sequence[str] = ()) -> str:
    """What somebody needs to look into a problem, ready to be pasted. `how`
    adds lines on how NfoForge runs."""
    lines = [
        f"{program_name} {__version__}",
        f"Python {platform.python_version()} on {platform.platform()}",
        *how,
        "",
        "Plugins:",
        *(
            [
                f"  {row.name} {row.version} ({row.status})"
                for row in plugin_rows(config)
            ]
            or ["  none"]
        ),
        "",
        "Profile check:",
        *([f"  {f.severity}: {f}" for f in check_profile(config)] or ["  no problems"]),
    ]
    current = next(iter(log_files(config.paths.logs)), None)
    if current is not None:
        tail = read_log(config.paths.logs, current.name).splitlines()[-REPORT_LINES:]
        lines += ["", f"The end of {current.name}:", *tail]
    return Redactor(config.paths)("\n".join(lines)) + "\n"
