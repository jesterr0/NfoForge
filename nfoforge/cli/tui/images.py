"""Picking screenshots from a grid of previews.

Each candidate (a screenshot, or a source/encode pair) is a cell showing its
images as coloured half-blocks: each character is two pixels, its foreground
the upper and its background the lower. That is ordinary text, so it looks the
same in every terminal, over SSH and inside tmux, and costs little to send.
It is enough to tell frames apart and spot a bad one (black, a fade,
credits), not to judge an encode: the review page is a key away for that
(see `nfoforge.cli.review_server`).

Terminal graphics (sixel, kitty's protocol) were tried and dropped: only a few
terminals have them, a scrolling grid of them clips in ways that change with
every redraw, and over SSH they send megabytes per redraw.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, ClassVar

from PIL import Image as PILImage
from rich.color import Color
from rich.console import Console, ConsoleOptions, RenderResult
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical
from textual.events import Resize
from textual.geometry import Size
from textual.widget import Widget
from textual.widgets import Input, Label, Static

from nfoforge.cli.review_server import DEFAULT_PORT, ReviewServer, show_review_page
from nfoforge.cli.tui.questions import Form
from nfoforge.core.screenshots.review import AUTO
from nfoforge.core.workflow.decisions import Decision

_CELL_WIDTH = 38
"""The narrowest a cell gets; an 80-column terminal fits two."""
_THUMBNAIL = (320, 180)
"""Previews are scaled down to this first: no cell is wider than this in
characters, and a 4K frame kept whole would only slow every redraw."""
_UPPER_HALF = "\u2580"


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


def half_blocks(image: PILImage.Image, width: int) -> list[list[Segment]]:
    """`image` as rows of half-block characters, `width` wide.

    Each character is two pixels: the upper one its colour, the lower one its
    background.
    """
    width = max(1, width)
    rows = BlockImage.rows_for(image, width)
    pixels = image.convert("RGB").resize(
        (width, rows * 2), PILImage.Resampling.BILINEAR
    )
    data = pixels.tobytes()  # RGB, row by row

    def colour(x: int, y: int) -> Color:
        at = (y * width + x) * 3
        return Color.from_rgb(data[at], data[at + 1], data[at + 2])

    lines: list[list[Segment]] = []
    for row in range(rows):
        lines.append(
            [
                Segment(
                    _UPPER_HALF,
                    Style(color=colour(x, row * 2), bgcolor=colour(x, row * 2 + 1)),
                )
                for x in range(width)
            ]
        )
    return lines


class _Lines:
    def __init__(self, lines: list[list[Segment]]) -> None:
        self.lines = lines

    def __rich_console__(
        self, _console: Console, _options: ConsoleOptions
    ) -> RenderResult:
        for line in self.lines:
            yield from line
            yield Segment.line()


class BlockImage(Widget):
    """A preview drawn in half-blocks, as wide as it is given, as tall as its
    shape needs."""

    DEFAULT_CSS = """
    BlockImage { width: 1fr; height: auto; }
    """

    def __init__(self) -> None:
        super().__init__()
        self.image: PILImage.Image | None = None
        self.problem = ""
        self._drawn: tuple[int, list[list[Segment]]] | None = None

    @staticmethod
    def rows_for(image: PILImage.Image, width: int) -> int:
        """Rows that keep `image`'s shape `width` characters wide.

        A character is about twice as tall as it is wide, and holds two
        pixels one above the other, so each pixel is close to square.
        """
        return max(1, round(width * image.height / image.width / 2))

    def show(self, image: PILImage.Image | None) -> None:
        self.image = image
        self.problem = "" if image is not None else "(could not be read)"
        self._drawn = None
        self.refresh(layout=True)

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        if self.image is None:
            return 1
        return self.rows_for(self.image, width)

    def render(self) -> Any:
        if self.image is None:
            return Text(self.problem or "loading...", style="dim")
        width = self.content_size.width
        if self._drawn is None or self._drawn[0] != width:
            # drawn again only when the cell's width changes
            self._drawn = (width, half_blocks(self.image, width))
        return _Lines(self._drawn[1])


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
    Candidate BlockImage { margin-right: 1; }
    Candidate BlockImage:last-of-type { margin-right: 0; }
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
                yield BlockImage()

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
        list(self.query(BlockImage))[index].show(preview)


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
