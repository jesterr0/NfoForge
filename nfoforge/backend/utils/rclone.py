"""The few rclone commands that sending a release takes.

The user sets rclone up themselves: a remote's address and login are in rclone's
own configuration, and never in NfoForge's.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any

from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.subprocess_flags import get_subprocess_creation_flags
from nfoforge.exceptions import ProcessCancelled
from nfoforge.utils.secret_redaction import scrub_secrets

# two characters or more, since one is a Windows drive
_REMOTE = re.compile(r"^([\w.+@-][\w .+@-]*[\w.+@-]):")
_NOT_FOUND = 3
"""rclone's exit code for a folder that is not there."""
_ANSWER_SECONDS = 120
_TIDY_SECONDS = 30
_OLDEST = (1, 65)
"""Older ones write a file under its final name while it is still being sent
(before 1.63), or cannot be told what to call it until then."""
_PARTIAL = ".nfoforge"
"""What the name of a file ends in until it is whole. rclone takes 16 characters
at most, and puts a checksum of up to 9 before it."""
_WILDCARDS = re.compile(r"([*?\[\]{}\\])")
_LOG_PREFIX = re.compile(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d \w+\s*: ")


class RcloneError(Exception):
    """rclone could not do what it was asked, and why."""


def remote_name(path: str) -> str | None:
    """The remote in `seedbox:movies`; None for a path that is not rclone's."""
    match = _REMOTE.match(path.strip())
    return match[1] if match else None


def join(folder: str, name: str) -> str:
    return folder + name if folder.endswith((":", "/")) else f"{folder}/{name}"


@contextmanager
def _list_file(names: Iterable[str]) -> Generator[str]:
    """The names in a file, which rclone takes as they are: brackets and other
    wildcards in a release's name are not read as such."""
    with tempfile.TemporaryDirectory(prefix="nfoforge-") as folder:
        path = Path(folder) / "files.txt"
        path.write_text(
            "".join(f"{name}\n" for name in names), encoding="utf-8", newline="\n"
        )
        yield str(path)


@dataclass(frozen=True, slots=True)
class Rclone:
    program: Path

    def _command(self, *arguments: str) -> list[str]:
        # nobody is there to type the password of an encrypted configuration
        return [str(self.program), "--ask-password=false", *arguments]

    def _run(
        self,
        *arguments: str,
        allowed: tuple[int, ...] = (0,),
        timeout: float | None = _ANSWER_SECONDS,
    ) -> tuple[int, str]:
        try:
            done = cancellation.run(
                self._command(*arguments),
                capture_output=True,
                stdin=subprocess.DEVNULL,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=get_subprocess_creation_flags(),
            )
        except subprocess.TimeoutExpired as error:
            raise RcloneError("rclone did not get an answer in time") from error
        except OSError as error:
            raise RcloneError(f"rclone could not be started: {error}") from error
        if done.returncode not in allowed:
            lines = [line for line in done.stderr.splitlines() if line.strip()]
            raise RcloneError(
                _said(lines[-1:] and [_LOG_PREFIX.sub("", lines[-1])], done.returncode)
            )
        return done.returncode, done.stdout

    def _tidy(self, *arguments: str) -> None:
        """Run what is only cleaning up: also in a run that was cancelled, and
        without a word when it fails, since the connection may be what did."""
        try:
            subprocess.run(  # noqa: S603 - our own argv, no shell
                self._command("--contimeout=10s", "--retries=1", *arguments),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=_TIDY_SECONDS,
                creationflags=get_subprocess_creation_flags(),
            )
        except (OSError, subprocess.SubprocessError):
            pass

    def too_old(self) -> str:
        """The version, when it is one that cannot be used; else empty."""
        _code, out = self._run("version")
        found = re.search(r"v(\d+)\.(\d+)\S*", out)
        if found and (int(found[1]), int(found[2])) < _OLDEST:
            return found[0]
        return ""

    def remotes(self) -> set[str]:
        _code, out = self._run("listremotes")
        return {line.strip().removesuffix(":") for line in out.splitlines()}

    def has_folder(self, folder: str) -> bool:
        code, out = self._run("lsjson", "--stat", "--", folder, allowed=(0, _NOT_FOUND))
        return code == 0 and bool((json.loads(out) or {}).get("IsDir"))

    def sizes(self, folder: str, names: Iterable[str]) -> dict[str, int]:
        """The size of each of these files that is in `folder`. Only they are
        looked up, so a big library is not read through."""
        if not (names := list(names)):
            return {}
        with _list_file(names) as listed:
            code, out = self._run(
                "lsjson",
                "--recursive",
                "--files-only",
                "--no-modtime",
                "--no-mimetype",
                f"--files-from-raw={listed}",
                "--",
                folder,
                allowed=(0, _NOT_FOUND),
            )
        if code == _NOT_FOUND:
            return {}
        return {item["Path"]: int(item["Size"]) for item in json.loads(out)}

    def free_space(self, folder: str) -> int | None:
        """In bytes; None when the server does not tell."""
        try:
            _code, out = self._run("about", "--json", "--", folder)
            free = json.loads(out).get("free")
        except (RcloneError, ValueError):
            return None
        return int(free) if free is not None else None

    def rename(self, before: str, after: str) -> None:
        # one a server cannot rename is copied, which can take any time
        self._run("moveto", "--immutable", "--", before, after, timeout=None)

    def drop_empty(self, folder: str) -> None:
        """Remove `folder` and those in it that have no files."""
        self._tidy("rmdirs", "--", folder)

    def drop_partial(self, folder: str, names: Iterable[str]) -> None:
        """Remove what an earlier `copy` of these files left unfinished."""
        with _list_file(map(_partial_pattern, names)) as listed:
            self._tidy("delete", f"--include-from={listed}", "--", folder)

    def copy(
        self,
        source: Path,
        folder: str,
        names: Iterable[str],
        report: Callable[[int, float | None], None],
        stopping: Callable[[], bool],
    ) -> None:
        """Copy these files of `source` to `folder`. `report` gets the bytes sent
        and the seconds left, about once a second."""
        with _list_file(names) as listed:
            command = self._command(
                "copy",
                "--use-json-log",
                "--stats=1s",
                "--stats-log-level=NOTICE",
                "--no-traverse",
                "--immutable",
                f"--partial-suffix={_PARTIAL}",
                f"--files-from-raw={listed}",
                "--",
                str(source),
                folder,
            )
            try:
                process = subprocess.Popen(  # noqa: S603 - our own argv, no shell
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=get_subprocess_creation_flags(),
                )
            except OSError as error:
                raise RcloneError(f"rclone could not be started: {error}") from error
            problems: list[str] = []
            with process:
                cancellation.track(process)
                try:
                    for line in process.stderr or ():
                        if stopping():
                            raise ProcessCancelled("The upload was stopped when asked")
                        _follow(line, report, problems)
                except BaseException:
                    cancellation.kill_tree(process)
                    raise
        cancellation.raise_if_cancelled()
        if process.returncode:
            raise RcloneError(_said(problems[-1:], process.returncode))


def _partial_pattern(name: str) -> str:
    """An rclone filter for the names a file can have while it is being sent. The
    end of a long one is cut off to make room for the suffix."""
    if len(name.rpartition("/")[2].encode("utf-8")) > 100:
        name = name[: -len(_PARTIAL) - 9]
    return "/" + _WILDCARDS.sub(r"\\\1", name) + "*" + _PARTIAL


def _follow(
    line: str, report: Callable[[int, float | None], None], problems: list[str]
) -> None:
    try:
        entry: Any = json.loads(line)
    except ValueError:
        entry = None
    if not isinstance(entry, dict):
        if line.strip():
            problems.append(line.strip())
        return
    if stats := entry.get("stats"):
        report(int(stats.get("bytes") or 0), stats.get("eta"))
    elif entry.get("level") in ("error", "critical", "fatal"):
        where = f"{entry['object']}: " if entry.get("object") else ""
        problems.append(where + str(entry.get("msg") or "").strip())


def _said(lines: list[str], code: int) -> str:
    said = lines[0] if lines else f"it ended with code {code}"
    return scrub_secrets(f"rclone: {said}")
