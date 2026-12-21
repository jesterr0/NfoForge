"""The full-screen run: stages, progress, log, and the run's questions.

The run is ordinary blocking code (`Workflow.start` / `resume`), so it goes on
a thread of its own while the interface keeps the main one. It reaches the
interface two ways, both through `App.call_from_thread`:

- `emit` (the `EventSink`) shows each event as it comes.
- `ask` puts a `QuestionScreen` up and blocks the run's thread until it is
  answered.

When the run ends the screen stays, so its log can be read, until the person
closes it. `run_in_tui` then hands back what the run returned, and the
warnings and errors it logged, for the caller to report in the terminal.

Ctrl+Q at a question stops the run there, as declining does at a prompt. While
the run is working it is asked to stop at its next question; a second Ctrl+Q
leaves at once and the command ends as interrupted.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
import threading
from typing import Any, ClassVar

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Label, ProgressBar, RichLog, Static

from nfoforge.cli.tui.questions import QuestionScreen
from nfoforge.core.workflow.decisions import DECLINED, Decision
from nfoforge.core.workflow.events import (
    Event,
    EventSink,
    JobStateChanged,
    LogLevel,
    LogLine,
    ProgressEvent,
    StageFinished,
    StageStarted,
)
from nfoforge.core.workflow.stages import Stage

type Ask = Callable[[Decision], Any]
type Job[T] = Callable[[Ask, EventSink], T]

_STYLES = {
    LogLevel.WARNING: "yellow",
    LogLevel.ERROR: "bold red",
}


@dataclass
class TuiOutcome[T]:
    """How a run in the full-screen interface ended."""

    ended: bool = False
    """The run came to an end, whether it returned or raised."""
    result: T | None = None
    error: BaseException | None = None
    """What the run raised, to be raised again outside the interface."""
    interrupted: bool = False
    """The person left while the run was still working."""
    notices: list[LogLine] = field(default_factory=list)
    """The warnings and errors the run logged, to print once the screen is gone."""


class _Sink:
    def __init__(self, app: RunApp[Any]) -> None:
        self._app = app

    def emit(self, event: Event, /) -> None:
        self._app.from_run(self._app.show_event, event)


class RunApp[T](App[None]):
    """Shows one run, and asks its questions."""

    CSS = """
    #body { height: 1fr; }
    #stages { width: 22; border-right: solid $panel-lighten-2; padding: 0 1; }
    #main { width: 1fr; }
    #log { height: 1fr; }
    #status { height: auto; padding: 0 1; }
    #progress-row { height: 1; padding: 0 1; }
    #progress-text { width: 1fr; }
    #progress { width: auto; }
    """

    ENABLE_COMMAND_PALETTE = False

    BINDINGS: ClassVar = [
        Binding("ctrl+q", "stop", "Stop", priority=True),
        Binding("enter,q,escape", "close", "Close", show=False),
    ]

    def __init__(
        self, title: str, job: Job[T], *, review_port: int | None = None
    ) -> None:
        super().__init__()
        self.review_port = review_port
        """Where the screenshot review page is served from, when it is."""
        self.title = "NfoForge"
        self.sub_title = title
        self.job = job
        self.outcome: TuiOutcome[T] = TuiOutcome()
        self._stages: dict[str, str] = {str(stage): "" for stage in Stage}
        self._finished = False
        self._stopping = False
        self._thread: threading.Thread | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="body"):
            yield Static(id="stages")
            with Vertical(id="main"):
                yield RichLog(id="log", wrap=True, markup=False)
                with Horizontal(id="progress-row"):
                    yield Label("", id="progress-text")
                    yield ProgressBar(id="progress", show_eta=False)
                yield Label("Working", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self._draw_stages()
        self.query_one("#progress-row").display = False
        self._thread = threading.Thread(
            target=self._run, name="nfoforge-run", daemon=True
        )
        self._thread.start()

    # -- the run's thread --------------------------------------------------
    def _run(self) -> None:
        try:
            self.outcome.result = self.job(self.ask, _Sink(self))
        except BaseException as error:  # raised again outside the interface
            self.outcome.error = error
        self.outcome.ended = True
        self.from_run(self._run_ended)

    def from_run(self, callback: Callable[..., Any], *args: Any) -> Any:
        """Call `callback` on the interface's thread; nothing once it is gone."""
        if not self.is_running:
            return None
        try:
            return self.call_from_thread(callback, *args)
        except RuntimeError:  # the interface closed meanwhile
            return None

    def ask(self, decision: Decision) -> Any:
        """Put `decision` to the person and wait for the answer."""
        if self._stopping:
            return DECLINED
        answer: Future[Any] = Future()

        def show() -> None:
            self.query_one("#status", Label).update("Waiting for an answer")
            self.push_screen(QuestionScreen(decision), answer.set_result)

        self.from_run(show)
        if not self.is_running and not answer.done():
            return DECLINED
        result = answer.result()
        if result is DECLINED:
            self._stopping = True
        self.from_run(self._working)
        return result

    # -- the interface's thread ----------------------------------------------
    def _working(self) -> None:
        if not self._finished:
            self.query_one("#status", Label).update(
                "Stopping at the next question" if self._stopping else "Working"
            )

    def _draw_stages(self) -> None:
        text = Text()
        marks = {"": "  ", "running": "> ", "done": "+ "}
        for stage, state in self._stages.items():
            style = {"running": "bold", "done": "green", "": "dim"}[state]
            text.append(f"{marks[state]}{stage.replace('_', ' ')}\n", style=style)
        self.query_one("#stages", Static).update(text)

    def show_event(self, event: Event) -> None:
        log = self.query_one("#log", RichLog)
        if isinstance(event, StageStarted):
            for stage, state in self._stages.items():
                if state == "running":
                    self._stages[stage] = "done"
            self._stages[event.stage] = "running"
            self._draw_stages()
            self.query_one("#progress-row").display = False
            log.write(Text(f"== {event.stage.replace('_', ' ')} ==", style="bold"))
        elif isinstance(event, StageFinished):
            self._stages[event.stage] = "done"
            self._draw_stages()
            self.query_one("#progress-row").display = False
        elif isinstance(event, ProgressEvent):
            self.query_one("#progress-row").display = True
            self.query_one("#progress-text", Label).update(Text(event.message))
            bar = self.query_one("#progress", ProgressBar)
            if event.current is not None and event.total:
                bar.update(total=event.total, progress=event.current)
            elif event.percent is not None:
                bar.update(total=100, progress=event.percent)
            else:
                bar.update(total=None)
        elif isinstance(event, LogLine):
            if event.level is LogLevel.DEBUG:
                return
            if event.level in _STYLES:
                self.outcome.notices.append(event)
                text = Text(
                    f"{event.level}: {event.message}", style=_STYLES[event.level]
                )
            else:
                text = Text(event.message)
            log.write(text)
        elif isinstance(event, JobStateChanged):
            detail = f": {event.detail}" if event.detail else ""
            log.write(Text(f"Job {event.state}{detail}", style="dim"))

    def _run_ended(self) -> None:
        self._finished = True
        for stage, state in self._stages.items():
            if state == "running":
                self._stages[stage] = "done"
        self._draw_stages()
        self.query_one("#progress-row").display = False
        ending = "The run ended" if self.outcome.error is None else "The run failed"
        self.query_one("#status", Label).update(
            Text(f"{ending}. Enter closes this screen.", style="bold")
        )

    def action_close(self) -> None:
        if self._finished:
            self.exit()

    def action_stop(self) -> None:
        if isinstance(self.screen, QuestionScreen):
            self.screen.action_stop()
        elif self._finished:
            self.exit()
        elif self._stopping:
            self.outcome.interrupted = True
            self.exit()
        else:
            self._stopping = True
            self._working()
            self.notify("Stopping at the next question. Ctrl+Q again leaves now.")


def run_in_tui[T](
    title: str, job: Job[T], *, review_port: int | None = None
) -> TuiOutcome[T]:
    """Run `job` in the full-screen interface and say how it ended.

    `job` is given the `ask` and `EventSink` to run with. What it raises is in
    the outcome's `error`.
    """
    # it asks the terminal what it can draw, which it cannot once Textual has
    # taken the terminal over
    import textual_image.widget  # noqa: F401

    app = RunApp(title, job, review_port=review_port)
    app.run()
    if not app.outcome.ended:
        # left before the run ended
        app.outcome.interrupted = True
    return app.outcome
