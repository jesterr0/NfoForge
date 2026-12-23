"""A run's questions, one form per shape.

`QuestionScreen` puts a `Decision` on screen and dismisses with its answer,
already held to its shape by `check_answer`, or with `DECLINED` when the
person stops the run there. The form inside it comes from `form_for`, which
dispatches on the decision's shape the way the line prompter does.

Every form answers `value()` with what was entered, in a form `check_answer`
takes, and posts `Form.Submitted` when the person is done (Enter, or a button).
The screen checks the value and shows what is wrong with it, so a form never
validates on its own.
"""

from __future__ import annotations

from typing import Any, ClassVar

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import (
    Button,
    Input,
    Label,
    OptionList,
    Select,
    SelectionList,
    Static,
)
from textual.widgets.option_list import Option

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
from nfoforge.core.workflow.review import review_text

_SHOWN = 200
"""At most this many items of a question's context are listed with it."""


class Form(Widget):
    """The part of a question where its answer is entered."""

    DEFAULT_CSS = """
    Form { height: auto; }
    """

    class Submitted(Message):
        """The person is done; `value` is given when the form knows it outright."""

        def __init__(self, value: Any = None, *, given: bool = False) -> None:
            super().__init__()
            self.value = value
            self.given = given

    def __init__(self, decision: Decision) -> None:
        super().__init__()
        self.decision = decision

    def value(self) -> Any:
        raise NotImplementedError

    def submit(self, value: Any = None, *, given: bool = False) -> None:
        self.post_message(self.Submitted(value, given=given))


# --------------------------------------------------------------------------
# forms
# --------------------------------------------------------------------------
class ConfirmForm(Form):
    """Yes or no, with what the question is about listed above it."""

    BINDINGS: ClassVar = [
        Binding("y", "answer(True)", "Yes"),
        Binding("n", "answer(False)", "No"),
    ]

    def compose(self) -> ComposeResult:
        shown: list[str] = []
        for key in ("matches", "files"):
            items = self.decision.context.get(key)
            if isinstance(items, dict):
                shown += [f"{src} -> {dst}" for src, dst in items.items()]
            elif isinstance(items, list):
                shown += [str(item) for item in items]
        if shown:
            extra = len(shown) - _SHOWN
            text = "\n".join(shown[:_SHOWN]) + (
                f"\n... and {extra} more" if extra > 0 else ""
            )
            with VerticalScroll(classes="listing"):
                yield Static(Text(text))
        default = bool(self.decision.default)
        with Horizontal(classes="buttons"):
            yield Button("Yes", id="yes", variant="primary" if default else "default")
            yield Button("No", id="no", variant="default" if default else "primary")

    def on_mount(self) -> None:
        self.query_one("#yes" if self.decision.default else "#no").focus()

    def value(self) -> Any:
        focused = self.app.focused
        return bool(focused is not None and focused.id == "yes")

    def action_answer(self, answer: bool) -> None:
        self.submit(answer, given=True)

    @on(Button.Pressed, "#yes, #no")
    def _pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.submit(event.button.id == "yes", given=True)


class ChoiceForm(Form):
    """One of a list; Enter takes the highlighted one."""

    def compose(self) -> ComposeResult:
        yield OptionList(
            *(
                Option(Text(label_of(self.decision, option)), id=str(index))
                for index, option in enumerate(self.decision.options)
            ),
            markup=False,
        )

    def on_mount(self) -> None:
        options = list(self.decision.options)
        listing = self.query_one(OptionList)
        if self.decision.default in options:
            listing.highlighted = options.index(self.decision.default)
        listing.focus()

    def value(self) -> Any:
        index = self.query_one(OptionList).highlighted
        return None if index is None else self.decision.options[index]

    @on(OptionList.OptionSelected)
    def _selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.submit(self.decision.options[event.option_index], given=True)


class MultiForm(Form):
    """Several of a list: Space ticks, Enter is done."""

    BINDINGS: ClassVar = [Binding("enter", "done", "Done", priority=True)]

    def compose(self) -> ComposeResult:
        default = self.decision.default
        picked = set(default) if isinstance(default, list | tuple) else set()
        yield SelectionList[str](
            *(
                (Text(label_of(self.decision, option)), option, option in picked)
                for option in self.decision.options
            )
        )
        context = self.decision.context
        minimum = int(context.get("minimum") or 0)
        maximum = int(context.get("maximum") or 0)
        limits = []
        if minimum:
            limits.append(f"at least {minimum}")
        if maximum:
            limits.append(f"at most {maximum}")
        yield Label(
            "Space ticks, Enter is done"
            + (f"; choose {' and '.join(limits)}" if limits else ""),
            classes="help",
        )

    def on_mount(self) -> None:
        self.query_one(SelectionList).focus()

    def value(self) -> Any:
        chosen = set(self.query_one(SelectionList).selected)
        # in the question's order, whatever order they were ticked in
        return [option for option in self.decision.options if option in chosen]

    def action_done(self) -> None:
        self.submit()


class TextForm(Form):
    def compose(self) -> ComposeResult:
        numeric, optional = text_rules(self.decision)
        default = self.decision.default
        yield Input(
            value=str(default) if isinstance(default, str | int) and default else None,
            placeholder="empty to skip" if optional else "",
            type="integer" if numeric else "text",
        )

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def value(self) -> Any:
        return self.query_one(Input).value

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        self.submit()


class FieldsForm(Form):
    """A value per field. Enter moves to the next field, and on the last is done."""

    def compose(self) -> ComposeResult:
        tokens = self.decision.kind is DecisionKind.PROMPT_TOKENS
        for item in fields_of(self.decision):
            note = "" if item.required or tokens else " (optional)"
            yield Label(f"{item.title}{note}")
            yield Input(
                value=item.default or None,
                password=item.kind is FieldKind.SECRET,
                placeholder="a file or folder" if item.kind is FieldKind.PATH else "",
                name=item.name,
            )

    def on_mount(self) -> None:
        inputs = self.query(Input)
        if inputs:
            inputs.first().focus()

    def value(self) -> Any:
        values: dict[str, str] = {}
        for box in self.query(Input):
            if box.value or self.decision.kind is DecisionKind.PROMPT_TOKENS:
                values[str(box.name)] = box.value
        return values

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        inputs = list(self.query(Input))
        position = inputs.index(event.input)
        if position + 1 < len(inputs):
            inputs[position + 1].focus()
        else:
            self.submit()


class MappingForm(Form):
    """A picker per row, so a long option list is searched one row at a time."""

    BINDINGS: ClassVar = [Binding("ctrl+s", "done", "Done")]

    def compose(self) -> ComposeResult:
        labels = self.decision.context.get("row_labels") or {}
        default = self.decision.default
        given = default if isinstance(default, dict) else {}
        options = [
            (Text(label_of(self.decision, option)), option)
            for option in self.decision.options
        ]
        optional = bool(self.decision.context.get("optional"))
        with VerticalScroll(classes="rows"):
            for index, row in enumerate(rows_of(self.decision)):
                yield Label(Text(str(labels.get(row, row))))
                chosen = given.get(row)
                yield Select(
                    options,
                    prompt="none" if optional else "Choose",
                    value=chosen if chosen in self.decision.options else Select.NULL,
                    name=row,
                    id=f"row-{index}",
                    compact=True,
                )
        yield Label("Pick one for each row; Ctrl+S is done", classes="help")

    def on_mount(self) -> None:
        pickers = self.query(Select)
        if pickers:
            pickers.first().focus()

    def value(self) -> Any:
        mapping: dict[str, Any] = {}
        for picker in self.query(Select):
            chosen = picker.value
            mapping[str(picker.name)] = None if chosen is Select.NULL else chosen
        return mapping

    def action_done(self) -> None:
        self.submit()


class ReviewForm(Form):
    """What each tracker is sent, to read, and the trackers to go ahead with.

    Uploading takes the button: Enter elsewhere does nothing, so it cannot be
    pressed by reflex.
    """

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="review", can_focus=True):
            yield Static(Text(review_text(self.decision)))
        yield SelectionList[str](
            *(
                (
                    Text(
                        item["label"]
                        + (f" ({item['problem']})" if item["problem"] else "")
                    ),
                    item["name"],
                    bool(item["selected"]),
                )
                for item in self.decision.context["trackers"]
            )
        )
        with Horizontal(classes="buttons"):
            yield Button("Upload", id="upload", variant="primary")
        yield Label(
            "Tab moves between the text, the trackers (Space ticks) and Upload",
            classes="help",
        )

    def on_mount(self) -> None:
        self.query_one(VerticalScroll).focus()

    def value(self) -> Any:
        return {"trackers": list(self.query_one(SelectionList).selected)}

    @on(Button.Pressed, "#upload")
    def _pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.submit()


class EpisodesForm(Form):
    """A season and episode for each file."""

    BINDINGS: ClassVar = [Binding("ctrl+s", "done", "Done")]

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="rows"):
            for index, name in enumerate(rows_of(self.decision)):
                yield Label(Text(name))
                yield Input(
                    placeholder="S01E02", name=name, id=f"row-{index}", compact=True
                )
        yield Label("Give each file's season and episode, e.g. S01E02", classes="help")

    def on_mount(self) -> None:
        inputs = self.query(Input)
        if inputs:
            inputs.first().focus()

    def value(self) -> Any:
        return {str(box.name): box.value for box in self.query(Input)}

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        inputs = list(self.query(Input))
        position = inputs.index(event.input)
        if position + 1 < len(inputs):
            inputs[position + 1].focus()
        else:
            self.submit()

    def action_done(self) -> None:
        self.submit()


def form_for(decision: Decision) -> Form:
    """The form that answers `decision`."""
    shape = decision.answer_shape
    if shape is DecisionShape.CONFIRM:
        return ConfirmForm(decision)
    if shape is DecisionShape.CHOICE and decision.options:
        return ChoiceForm(decision)
    if shape is DecisionShape.MULTI:
        return MultiForm(decision)
    if shape is DecisionShape.FIELDS:
        return FieldsForm(decision)
    if shape is DecisionShape.MAPPING:
        if decision.kind is DecisionKind.EPISODE_MAPPING and not decision.options:
            return EpisodesForm(decision)
        return MappingForm(decision)
    if shape is DecisionShape.REVIEW:
        return ReviewForm(decision)
    if shape is DecisionShape.IMAGES:
        # imported here: it loads the image renderers
        from nfoforge.cli.tui.images import ImagesForm

        return ImagesForm(decision)
    return TextForm(decision)


# --------------------------------------------------------------------------
# the screen
# --------------------------------------------------------------------------
class QuestionScreen(ModalScreen[Any]):
    """One question. Dismisses with the checked answer, or `DECLINED`."""

    DEFAULT_CSS = """
    QuestionScreen { align: center middle; }
    QuestionScreen > #question {
        width: 100%; max-width: 120; height: auto; max-height: 100%;
        border: thick $accent; background: $surface; padding: 0 1;
    }
    QuestionScreen #prompt { text-style: bold; margin-bottom: 1; }
    QuestionScreen #hint, QuestionScreen .help { color: $text-muted; }
    QuestionScreen #problem { color: $error; height: auto; }
    QuestionScreen .listing { height: auto; max-height: 8; margin-bottom: 1; }
    QuestionScreen .review { height: auto; max-height: 10; margin-bottom: 1; }
    QuestionScreen .rows { height: auto; max-height: 14; }
    QuestionScreen > #question.images { max-width: 100%; }
    QuestionScreen .buttons { height: auto; margin-top: 1; }
    QuestionScreen .buttons Button { margin-right: 2; }
    QuestionScreen OptionList, QuestionScreen SelectionList { max-height: 14; }
    """

    def __init__(self, decision: Decision) -> None:
        super().__init__()
        self.decision = decision

    def compose(self) -> ComposeResult:
        wide = self.decision.answer_shape is DecisionShape.IMAGES
        with Vertical(id="question", classes="images" if wide else ""):
            yield Static(Text(self.decision.prompt), id="prompt")
            yield form_for(self.decision)
            yield Static("", id="problem")
            hint = "Ctrl+Q stops the run here"
            if self.decision.hint:
                hint = f"{hint}; answered in advance with: {self.decision.hint}"
            yield Static(Text(hint), id="hint")

    def on_mount(self) -> None:
        self.query_one("#question").border_title = self.decision.id

    @on(Form.Submitted)
    def _submitted(self, event: Form.Submitted) -> None:
        event.stop()
        form = self.query_one(Form)
        value = event.value if event.given else form.value()
        try:
            answer = check_answer(self.decision, value)
        except AnswerError as error:
            self.query_one("#problem", Static).update(Text(f"{error}."))
            return
        self.dismiss(answer)

    def action_stop(self) -> None:
        """Ctrl+Q, through the app: the run stops at this question."""
        self.dismiss(DECLINED)
