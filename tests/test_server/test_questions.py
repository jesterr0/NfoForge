"""What the page is told about a question."""

from nfoforge.core.workflow.decisions import Decision, DecisionKind, DecisionShape
from nfoforge.server.questions import question_payload


def _question(**context: object) -> dict[str, object]:
    return question_payload(
        Decision(
            DecisionKind.PLUGIN,
            "Where is the log?",
            subject="some-plugin:log",
            shape=DecisionShape.TEXT,
            context=dict(context),
        )
    )


def test_a_question_for_a_path_can_be_browsed_for() -> None:
    asked = _question(path="file", start="/srv/logs")
    assert (asked["path"], asked["start"]) == ("file", "/srv/logs")
    assert _question(path="folder")["start"] == ""


def test_any_other_text_is_typed() -> None:
    assert _question()["path"] == ""
    assert _question(path="/srv/log.txt", start="/srv")["path"] == ""
