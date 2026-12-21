"""Picking screenshots from a list of their numbers.

Each candidate (a screenshot, or a source/encode pair) is a cell with its
number and frame, ticked when picked. The terminal shows no pictures: they
were tried, as terminal graphics and as coloured text, and neither was worth
looking at. The review page shows them instead, opened in the browser on a
desktop or served through an SSH tunnel on a server (`O`, see
`nfoforge.cli.review_server`).
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, ClassVar

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid
from textual.events import Resize
from textual.widgets import Input, Label, Static

from nfoforge.cli.review_server import DEFAULT_PORT, ReviewServer, show_review_page
from nfoforge.cli.tui.questions import Form
from nfoforge.core.screenshots.review import AUTO
from nfoforge.core.workflow.decisions import Decision

_CELL_WIDTH = 24
"""The narrowest a cell gets; an 80-column terminal fits three."""

_FRAME = re.compile(r"__(\d+)\.\w+$")
"""FrameForge's names end in the frame number: `13a_source__90433.png`."""


class Candidate(Label, can_focus=True):
    """One pickable screenshot, or pair of them."""

    DEFAULT_CSS = """
    Candidate { width: 1fr; padding: 0 1; }
    Candidate.picked { color: $success; text-style: bold; }
    Candidate:focus { background: $accent 40%; }
    """

    def __init__(self, number: int, paths: list[str], picked: bool) -> None:
        super().__init__(classes="picked" if picked else "")
        self.number = number
        self.paths = paths
        self.update(self._title())

    @property
    def picked(self) -> bool:
        return self.has_class("picked")

    def _title(self) -> Text:
        mark = "[x]" if self.picked else "[ ]"
        name = Path(self.paths[0]).name if self.paths else ""
        frame = _FRAME.search(name)
        where = f"frame {frame.group(1)}" if frame else name
        return Text(
            f"{mark} {self.number:>2}  {where}", no_wrap=True, overflow="ellipsis"
        )

    def toggle(self) -> None:
        self.toggle_class("picked")
        self.update(self._title())

    def pick(self, picked: bool) -> None:
        if picked != self.picked:
            self.toggle()


class ImagesForm(Form):
    """Screenshot numbers, or `auto` for the ones the run would take."""

    DEFAULT_CSS = """
    ImagesForm Grid {
        grid-size: 3; grid-gutter: 0 1; height: auto; max-height: 55vh;
        overflow-y: auto;
    }
    """

    BINDINGS: ClassVar = [
        Binding("space", "pick", "Pick"),
        Binding("enter", "done", "Done", priority=True),
        Binding("a", "automatic", "Automatic picks"),
        Binding("o", "open_page", "Review page"),
        Binding("left", "move(-1)", show=False),
        Binding("right", "move(1)", show=False),
        Binding("up", "move_row(-1)", show=False),
        Binding("down", "move_row(1)", show=False),
    ]

    def __init__(self, decision: Decision) -> None:
        super().__init__(decision)
        context = decision.context
        self.groups: list[list[str]] = [
            [str(path) for path in group] for group in context.get("images") or ()
        ]
        self.automatic = {int(number) for number in context.get("automatic") or ()}
        self.page = str(context.get("review_page") or "")
        self._columns = 3
        self._server: ReviewServer | None = None

    def compose(self) -> ComposeResult:
        if not self.groups:
            # a job saved before questions carried their images
            yield Label(Text(f"See {self.page}" if self.page else ""))
            yield Input(value=AUTO, placeholder="1,4,7 or auto")
            yield Static("", id="served")
            return
        with Grid():
            for number, group in enumerate(self.groups, start=1):
                yield Candidate(number, group, number in self.automatic)
        yield Label(
            Text("Space picks, Enter is done, A: automatic picks, O: review page"),
            classes="help",
        )
        yield Static("", id="served")

    def on_mount(self) -> None:
        if not self.groups:
            self.query_one(Input).focus()
            return
        self.query(Candidate).first().focus()

    def on_resize(self, event: Resize) -> None:
        if not self.groups:
            return
        self._columns = max(1, event.size.width // _CELL_WIDTH)
        self.query_one(Grid).styles.grid_size_columns = self._columns

    # -- answering -------------------------------------------------------
    def _cells(self) -> list[Candidate]:
        return list(self.query(Candidate))

    def _current(self) -> int:
        focused = self.app.focused
        cells = self._cells()
        return cells.index(focused) if isinstance(focused, Candidate) else 0

    def value(self) -> Any:
        if not self.groups:
            return self.query_one(Input).value
        picked = {cell.number for cell in self._cells() if cell.picked}
        if picked == self.automatic:
            return AUTO
        return ",".join(str(number) for number in sorted(picked))

    def action_pick(self) -> None:
        if isinstance(self.app.focused, Candidate):
            self.app.focused.toggle()

    def action_automatic(self) -> None:
        for cell in self._cells():
            cell.pick(cell.number in self.automatic)

    def action_move(self, step: int) -> None:
        cells = self._cells()
        if cells:
            position = min(max(self._current() + step, 0), len(cells) - 1)
            cells[position].focus()

    def action_move_row(self, step: int) -> None:
        self.action_move(step * self._columns)

    def action_open_page(self) -> None:
        if not self.page:
            return
        if self._server is None:
            port = getattr(self.app, "review_port", None) or DEFAULT_PORT
            self._server = ReviewServer(Path(self.page), port)
        lines = show_review_page(self._server)
        self.query_one("#served", Static).update(Text("\n".join(lines)))

    def on_unmount(self) -> None:
        if self._server is not None:
            self._server.stop()

    def action_done(self) -> None:
        self.submit()

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        self.submit()
