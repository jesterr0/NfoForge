"""Showing a run in a terminal, and asking its questions there.

`ConsoleSink` renders the workflow's events: stage headings and log lines on
stdout, warnings and errors on stderr, and progress on one line that rewrites
itself when stdout is a terminal (and is left out when it is not, so a log
file is not flooded with it).

`TerminalPrompter` is the `ask` an interactive run uses. It puts each shape of
decision the way a person can answer it at a prompt: a numbered choice, a
yes/no, or a value per field or row, and asks again until the answer fits.
Ending the input (Ctrl-D / Ctrl-Z) declines.
"""

from __future__ import annotations

import getpass
from pathlib import Path
import re
import sys
from typing import Any, TextIO

from nfoforge.cli.review_server import DEFAULT_PORT, ReviewServer, show_review_page
from nfoforge.core.screenshots.review import AUTO, parse_picks, pick_problem
from nfoforge.core.workflow.answers import (
    AnswerError,
    FieldKind,
    check_answer,
    fields_of,
    label_of,
    rows_of,
    text_rules,
)
from nfoforge.core.workflow.decisions import (
    DECLINED,
    Decision,
    DecisionKind,
    DecisionShape,
)
from nfoforge.core.workflow.events import (
    Event,
    LogLevel,
    LogLine,
    ProgressEvent,
    StageStarted,
)
from nfoforge.core.workflow.review import review_text

_EPISODE = re.compile(r"^\s*s?(\d+)\s*(?:e|x|\s)\s*(\d+)\s*$", re.IGNORECASE)
_SHOWN = 20
"""At most this many items of a list are printed with a question."""


def is_interactive(
    stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout, no_input: bool = False
) -> bool:
    """Whether a question can be put to somebody.

    It needs both ends of a terminal: something to read the answer from, and
    somewhere the question is visible. A piped stdout has nobody watching it,
    and prompting there would stall on a question nobody can see.
    """
    if no_input:
        return False
    return bool(stdin.isatty()) and bool(stdout.isatty())


class ConsoleSink:
    def __init__(
        self,
        out: TextIO = sys.stdout,
        err: TextIO = sys.stderr,
        *,
        quiet: bool = False,
    ) -> None:
        self.out = out
        self.err = err
        self.quiet = quiet
        self._live = bool(getattr(out, "isatty", lambda: False)())
        self._progress_open = False
        self.shown_errors: set[str] = set()
        """Errors already printed, so the closing report does not repeat them."""

    def _end_progress(self) -> None:
        if self._progress_open:
            self.out.write("\n")
            self._progress_open = False

    def emit(self, event: Event, /) -> None:
        if isinstance(event, ProgressEvent):
            if self.quiet or not self._live:
                return
            text = event.message
            if event.current is not None and event.total:
                text += f" ({event.current}/{event.total})"
            elif event.percent is not None:
                text += f" {event.percent:.0f}%"
            self.out.write(f"\r\x1b[2K{text}")
            self.out.flush()
            self._progress_open = True
            return

        if isinstance(event, StageStarted):
            if not self.quiet:
                self._end_progress()
                self.out.write(f"== {event.stage.replace('_', ' ')} ==\n")
            return

        if isinstance(event, LogLine):
            if event.level is LogLevel.DEBUG:
                return
            self._end_progress()
            if event.level in (LogLevel.WARNING, LogLevel.ERROR):
                # keep the two streams in order when both go to one place
                self.out.flush()
                self.err.write(f"{event.level}: {event.message}\n")
                if event.level is LogLevel.ERROR:
                    self.shown_errors.add(event.message)
            elif not self.quiet:
                self.out.write(f"{event.message}\n")

    def finish(self) -> None:
        self._end_progress()
        self.out.flush()


class TerminalPrompter:
    """Answers a run's decisions by asking at the terminal."""

    def __init__(
        self,
        stdin: TextIO = sys.stdin,
        stdout: TextIO = sys.stdout,
        *,
        review_port: int = DEFAULT_PORT,
    ) -> None:
        self.stdin = stdin
        self.stdout = stdout
        self.review_port = review_port

    def _say(self, text: str) -> None:
        self.stdout.write(text + "\n")

    def _read(self, prompt: str) -> str | None:
        self.stdout.write(prompt)
        self.stdout.flush()
        line = self.stdin.readline()
        if not line:  # end of input
            self.stdout.write("\n")
            return None
        return line.strip()

    def _list(self, items: list[str]) -> None:
        for item in items[:_SHOWN]:
            self._say(f"  {item}")
        if len(items) > _SHOWN:
            self._say(f"  ... and {len(items) - _SHOWN} more")

    def __call__(self, decision: Decision) -> Any:
        self._say("")
        self._say(decision.prompt)
        shape = decision.answer_shape
        if shape is DecisionShape.CHOICE:
            return self._choose(decision)
        if shape is DecisionShape.CONFIRM:
            for key in ("matches", "files"):
                shown = decision.context.get(key)
                if isinstance(shown, dict):
                    self._list([f"{src} -> {dst}" for src, dst in shown.items()])
                elif isinstance(shown, list):
                    self._list([str(item) for item in shown])
            return self._yes_no(bool(decision.default))
        if shape is DecisionShape.IMAGES:
            return self._picks(decision.context)
        if shape is DecisionShape.FIELDS:
            return self._fields(decision)
        if shape is DecisionShape.REVIEW:
            return self._review(decision)
        if shape is DecisionShape.MULTI:
            return self._multi(decision)
        if shape is DecisionShape.MAPPING:
            if decision.kind is DecisionKind.EPISODE_MAPPING and not decision.options:
                return self._episodes(rows_of(decision))
            return self._mapping(decision)
        return self._text(decision)

    def _review(self, decision: Decision) -> Any:
        self._say(review_text(decision))
        self._say("")
        ready = [
            item["code"] for item in decision.context["trackers"] if item["selected"]
        ]
        yes = f"y uploads to {', '.join(ready)}; or name" if ready else "Name"
        while True:
            answer = self._read(f"{yes} the trackers, or q to stop: ")
            if answer is None or answer.lower() in {"q", "n", "no"}:
                return DECLINED
            if not answer:
                continue
            try:
                return check_answer(decision, answer)
            except AnswerError as error:
                self._say(f"{error}.")

    def _numbered(self, decision: Decision) -> list[str]:
        options = list(decision.options)
        for index, option in enumerate(options, start=1):
            marker = "*" if option == decision.default else " "
            self._say(f" {marker}{index:>3}. {label_of(decision, option)}")
        return options

    def _choose(self, decision: Decision) -> Any:
        options = self._numbered(decision)
        hint = " (Enter for *)" if decision.default in options else ""
        while True:
            answer = self._read(f"Choose 1-{len(options)}{hint}, or q to stop: ")
            if answer is None or answer.lower() == "q":
                return DECLINED
            if not answer and decision.default in options:
                return decision.default
            if answer.isdecimal() and 1 <= int(answer) <= len(options):
                return options[int(answer) - 1]
            self._say("Not one of the choices.")

    def _multi(self, decision: Decision) -> Any:
        options = self._numbered(decision)
        while True:
            answer = self._read(
                f"Numbers 1-{len(options)}, separated by commas, or q to stop: "
            )
            if answer is None or answer.lower() == "q":
                return DECLINED
            parts = [part for part in re.split(r"[,\s]+", answer) if part]
            if not all(
                part.isdecimal() and 1 <= int(part) <= len(options) for part in parts
            ):
                self._say("Not one of the choices.")
                continue
            try:
                return check_answer(
                    decision, [options[int(part) - 1] for part in parts]
                )
            except AnswerError as error:
                self._say(str(error))

    def _text(self, decision: Decision) -> Any:
        _numeric, optional = text_rules(decision)
        if decision.kind is DecisionKind.MAL_ID:
            prompt = "MyAnimeList ID (empty to skip): "
        else:
            prompt = "(empty to skip) > " if optional else "> "
        while True:
            answer = self._read(prompt)
            if answer is None:
                return DECLINED
            try:
                return check_answer(decision, answer)
            except AnswerError as error:
                self._say(f"{error}.")

    def _secret(self, prompt: str) -> str | None:
        if self.stdin is sys.stdin and self.stdin.isatty():
            try:
                return getpass.getpass(prompt, stream=self.stdout)
            except EOFError:
                self.stdout.write("\n")
                return None
        return self._read(prompt)

    def _fields(self, decision: Decision) -> Any:
        fields = fields_of(decision)
        if decision.kind is DecisionKind.PROMPT_TOKENS:
            # a token may be left empty, as the desktop app allows
            values: dict[str, str] = {}
            for item in fields:
                answer = self._read(f"{item.title}: ")
                if answer is None:
                    return DECLINED
                values[item.name] = answer
            return values
        while True:
            values = {}
            for item in fields:
                default = f" [{item.default}]" if item.default else ""
                optional = "" if item.required else " (optional)"
                prompt = f"{item.title}{optional}{default}: "
                while True:
                    if item.kind is FieldKind.SECRET:
                        answer = self._secret(prompt)
                    else:
                        answer = self._read(prompt)
                    if answer is None:
                        return DECLINED
                    if answer or item.default or not item.required:
                        break
                    self._say(f"{item.title} is needed.")
                if answer:
                    values[item.name] = answer
            try:
                return check_answer(decision, values)
            except AnswerError as error:
                self._say(f"{error}.")

    def _mapping(self, decision: Decision) -> Any:
        options = self._numbered(decision)
        optional = bool(decision.context.get("optional"))
        labels = decision.context.get("row_labels") or {}
        skip = ", Enter for none" if optional else ""
        mapping: dict[str, str | None] = {}
        for row in rows_of(decision):
            while True:
                answer = self._read(
                    f"{labels.get(row, row)} (1-{len(options)}{skip}): "
                )
                if answer is None:
                    return DECLINED
                if not answer and optional:
                    mapping[row] = None
                    break
                if answer.isdecimal() and 1 <= int(answer) <= len(options):
                    mapping[row] = options[int(answer) - 1]
                    break
                self._say("Not one of the choices.")
        return check_answer(decision, mapping)

    def _yes_no(self, default: bool) -> Any:
        suffix = "[Y/n]" if default else "[y/N]"
        while True:
            answer = self._read(f"{suffix} ")
            if answer is None:
                return DECLINED
            if not answer:
                return default
            if answer.lower() in {"y", "yes"}:
                return True
            if answer.lower() in {"n", "no"}:
                return False
            self._say("Answer y or n.")

    def _picks(self, context: dict[str, Any]) -> Any:
        page = context.get("review_page")
        server = ReviewServer(Path(page), self.review_port) if page else None
        try:
            return self._pick_numbers(context, server)
        finally:
            if server is not None:
                server.stop()

    def _pick_numbers(
        self, context: dict[str, Any], server: ReviewServer | None
    ) -> Any:
        total = int(context.get("candidates", 0))
        comparison = bool(context.get("comparison"))
        page_hint = ", o for the review page" if server else ""
        while True:
            answer = self._read(f"Numbers 1-{total} (Enter for auto{page_hint}): ")
            if answer is None:
                return DECLINED
            if server is not None and answer.lower() == "o":
                for line in show_review_page(server):
                    self._say(line)
                continue
            try:
                picks = parse_picks(answer, total)
            except ValueError as error:
                self._say(str(error))
                continue
            if picks is None:
                return AUTO
            problem = pick_problem(
                len(picks),
                comparison=comparison,
                minimum=int(context.get("minimum") or 0),
                maximum=int(context.get("maximum") or 0),
            )
            if problem:
                self._say(problem)
                continue
            return ",".join(str(index + 1) for index in picks)

    def _episodes(self, files: list[str]) -> Any:
        self._say("Give each file's season and episode, e.g. S01E02 or 1 2.")
        mapping: dict[str, dict[str, int]] = {}
        for name in files:
            while True:
                answer = self._read(f"{name}: ")
                if answer is None:
                    return DECLINED
                match = _EPISODE.match(answer)
                if match:
                    mapping[name] = {
                        "season": int(match.group(1)),
                        "episode": int(match.group(2)),
                    }
                    break
                self._say("Use S01E02 or 1 2.")
        return mapping
