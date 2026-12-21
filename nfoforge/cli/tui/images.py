"""Picking screenshots from a grid of previews.

Each candidate (a screenshot, or a source/encode pair) is a cell showing its
images. The picture is as good as the terminal allows: real pixels in
terminals that speak kitty's graphics protocol or sixel (kitty, WezTerm,
iTerm2, Windows Terminal), coloured half-blocks elsewhere (PuTTY, most tmux
setups). That is enough to tell frames apart, not to judge an encode, so the
review page is a key away for the full-size check.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import sys
from typing import Any, ClassVar
import webbrowser

from PIL import Image as PILImage
from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical
from textual.events import Resize
from textual.widgets import Input, Label, Static
from textual_image.widget import Image

from nfoforge.cli.tui.questions import Form
from nfoforge.core.screenshots.review import AUTO
from nfoforge.core.workflow.decisions import Decision

_CELL_WIDTH = 38
"""The narrowest a cell gets; an 80-column terminal fits two."""
_THUMBNAIL = (640, 360)
"""Previews are scaled down to this first: no terminal shows more in a cell,
and a grid of 4K frames at full size would take a while to draw."""


def _can_open_browser() -> bool:
    """Whether a browser would open on the screen this terminal is on.

    Not over SSH, and not on a Unix without a display, where `webbrowser`
    would start a text browser inside this very terminal.
    """
    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"):
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _preview(path: str) -> PILImage.Image | None:
    try:
        with PILImage.open(path) as image:
            image.thumbnail(_THUMBNAIL)
            return image.convert("RGB")
    except OSError:
        return None


def _framed(previews: list[PILImage.Image | None]) -> list[PILImage.Image | None]:
    """A pair's previews on one shared frame size, centred on black.

    A source and its encode are usually cropped differently, so drawn side by
    side at their own shapes they come out different heights. Padding (never
    stretching) puts them on the same footing, as the review page does.
    """
    present = [image for image in previews if image is not None]
    if len(present) < 2:
        return previews
    size = (
        max(image.width for image in present),
        max(image.height for image in present),
    )
    framed: list[PILImage.Image | None] = []
    for image in previews:
        if image is None or image.size == size:
            framed.append(image)
            continue
        canvas = PILImage.new("RGB", size)
        canvas.paste(
            image, ((size[0] - image.width) // 2, (size[1] - image.height) // 2)
        )
        framed.append(canvas)
    return framed


_FRAME = re.compile(r"__(\d+)\.\w+$")
"""FrameForge's names end in the frame number: `13a_source__90433.png`."""


class Candidate(Vertical, can_focus=True):
    """One pickable screenshot, or pair of them."""

    DEFAULT_CSS = """
    Candidate { height: auto; border: round $panel-lighten-2; padding: 0 1; }
    Candidate:focus { border: round $accent; }
    Candidate.picked { border: round $success; }
    Candidate.picked:focus { border: double $success; }
    Candidate Horizontal { height: auto; }
    Candidate Image { width: 1fr; height: auto; }
    Candidate .missing { width: 1fr; height: 6; color: $text-muted; }
    """

    def __init__(self, number: int, paths: list[str], picked: bool) -> None:
        super().__init__(classes="picked" if picked else "")
        self.number = number
        self.paths = paths

    @property
    def picked(self) -> bool:
        return self.has_class("picked")

    def compose(self) -> ComposeResult:
        yield Label(self._title(), classes="title")
        with Horizontal():
            for _path in self.paths:
                yield Image(None)

    def _title(self) -> Text:
        mark = "[x]" if self.picked else "[ ]"
        name = Path(self.paths[0]).name if self.paths else ""
        frame = _FRAME.search(name)
        where = f"frame {frame.group(1)}" if frame else name
        return Text(f"{mark} {self.number}  {where}")

    def toggle(self) -> None:
        self.toggle_class("picked")
        self.query_one(".title", Label).update(self._title())

    def pick(self, picked: bool) -> None:
        if picked != self.picked:
            self.toggle()

    def show(self, index: int, preview: PILImage.Image | None) -> None:
        image = list(self.query(Image))[index]
        if preview is None:
            image.remove()
            self.query_one(Horizontal).mount(
                Static("(could not be read)", classes="missing")
            )
        else:
            image.image = preview


class ImagesForm(Form):
    """Screenshot numbers, or `auto` for the ones the run would take."""

    DEFAULT_CSS = """
    ImagesForm Grid {
        grid-size: 2; grid-gutter: 0 1; height: auto; max-height: 55vh;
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
        self._columns = 2

    def compose(self) -> ComposeResult:
        if not self.groups:
            # a job saved before questions carried their images
            yield Label(Text(f"See {self.page}" if self.page else ""))
            yield Input(value=AUTO, placeholder="1,4,7 or auto")
            return
        with Grid():
            for number, group in enumerate(self.groups, start=1):
                yield Candidate(number, group, number in self.automatic)
        yield Label(
            Text("Space picks, Enter is done, A: automatic picks, O: review page"),
            classes="help",
        )

    def on_mount(self) -> None:
        if not self.groups:
            self.query_one(Input).focus()
            return
        self.query(Candidate).first().focus()
        self._load()

    @work(thread=True, exclusive=True)
    def _load(self) -> None:
        cells = list(self.query(Candidate))
        for cell in cells:
            previews = _framed([_preview(path) for path in cell.paths])
            for index, preview in enumerate(previews):
                self.app.call_from_thread(cell.show, index, preview)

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
        opened = False
        if _can_open_browser():
            try:
                opened = webbrowser.open(Path(self.page).as_uri())
            except (OSError, ValueError, webbrowser.Error):
                opened = False
        if not opened:
            # copy it to a machine with a browser, or serve the folder
            self.notify(f"Open {self.page} in a browser", timeout=10)

    def action_done(self) -> None:
        self.submit()

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        self.submit()
