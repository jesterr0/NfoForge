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


def _confirm(**context: object) -> dict[str, object]:
    return question_payload(
        Decision(
            DecisionKind.PLUGIN,
            "Continue?",
            subject="some-plugin:checks",
            shape=DecisionShape.CONFIRM,
            context=dict(context),
        )
    )


def test_an_encode_is_shown_beside_its_source() -> None:
    pair = {
        "title": "S01E01",
        "source": "a.src.mkv",
        "encode": "a.mkv",
        "fix": {"id": "plugin:some-plugin:source", "path": "/s/a.mkv", "given": False},
        "lengths": [60.0, 61.5],
        "facts": [
            {"label": "Frames", "source": "9", "encode": "8", "match": False},
            {"label": "Size", "source": "2 GiB", "encode": "1 GiB", "match": None},
        ],
        "problems": ["too short"],
        "notes": [],
        "checks": [
            {"group": "Video", "name": "Bitrate", "state": "warn", "message": "low"}
        ],
    }
    asked = _confirm(files=["a line for the terminal"], pairs=[pair])
    assert asked["pairs"] == [{**pair, "frames": False}]
    assert asked["move"] is None
    assert asked["listing"] == ["a line for the terminal"]
    assert _confirm()["pairs"] == []


def test_a_plugins_malformed_pairs_never_reach_the_page() -> None:
    asked = _confirm(
        pairs=[
            "text",
            {
                "source": None,
                "lengths": [60, "?"],
                "facts": [3, {"label": "Frames", "match": "yes"}],
                "problems": "one",
                "checks": [{"name": "Bitrate", "state": "maybe"}],
            },
        ]
    )
    assert asked["pairs"] == [
        {
            "title": "",
            "source": "",
            "encode": "",
            "lengths": [],
            "facts": [{"label": "Frames", "source": "", "encode": "", "match": None}],
            "problems": [],
            "notes": [],
            "checks": [],
            "fix": None,
            "frames": False,
        }
    ]
    assert _confirm(pairs="text")["pairs"] == []


def test_an_option_can_have_a_text_shown_over_it() -> None:
    options = question_payload(
        Decision(
            DecisionKind.PLUGIN,
            "Which?",
            subject="some-plugin:match",
            shape=DecisionShape.MULTI,
            options=("1", "2"),
            context={"labels": {"1": "a.mkv"}, "titles": {"1": "/srv/a.mkv"}},
        )
    )["options"]
    assert options == [
        {"value": "1", "label": "a.mkv", "title": "/srv/a.mkv"},
        {"value": "2", "label": "2"},
    ]
