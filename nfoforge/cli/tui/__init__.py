"""The command line's full-screen interface.

A run at a terminal shows here: the stages it goes through, its progress and
log, and each question it asks as a form for its shape (see
`nfoforge.core.workflow.decisions.DecisionShape`). It is one more `ask` and
`EventSink` for `Workflow`; the run itself is the same one `--plain` and the
desktop app drive.

It needs Textual, an optional install (the `tui` extra). Without it the
command line asks line by line, as `--plain` does.
"""

from __future__ import annotations

from importlib.util import find_spec

MISSING = (
    "the full-screen interface is not installed (the `tui` extra), so "
    "questions are asked line by line"
)


def available() -> bool:
    """Whether the full-screen interface can be opened."""
    return find_spec("textual") is not None and find_spec("textual_image") is not None
