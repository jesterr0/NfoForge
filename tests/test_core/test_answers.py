"""Question shapes, and holding every answer to its question's shape."""

from typing import Any

import pytest

from nfoforge.core.workflow.answers import (
    AnswerError,
    Field,
    FieldKind,
    check_answer,
    fields_of,
    label_of,
    rows_of,
    secret_fields,
)
from nfoforge.core.workflow.decisions import (
    Decision,
    DecisionKind,
    DecisionShape,
    plugin_subject,
)


def _plugin(shape: DecisionShape, **kwargs: Any) -> Decision:
    return Decision(
        DecisionKind.PLUGIN,
        "Question?",
        subject=plugin_subject("demo", "thing"),
        shape=shape,
        **kwargs,
    )


def test_built_in_kinds_keep_their_usual_shape() -> None:
    assert Decision(DecisionKind.RENAME, "?").answer_shape is DecisionShape.CONFIRM
    assert (
        Decision(DecisionKind.SEARCH_RESULT, "?").answer_shape is DecisionShape.CHOICE
    )
    assert (
        Decision(DecisionKind.EPISODE_MAPPING, "?").answer_shape
        is DecisionShape.MAPPING
    )
    assert (
        Decision(DecisionKind.PROMPT_TOKENS, "?").answer_shape is DecisionShape.FIELDS
    )
    assert (
        Decision(DecisionKind.SCREENSHOT_PICK, "?").answer_shape is DecisionShape.IMAGES
    )
    assert Decision(DecisionKind.MAL_ID, "?").answer_shape is DecisionShape.TEXT


def test_a_plugin_question_names_its_shape_and_subject() -> None:
    with pytest.raises(ValueError, match="shape"):
        Decision(DecisionKind.PLUGIN, "?", subject="demo:thing")
    with pytest.raises(ValueError, match="subject"):
        Decision(DecisionKind.PLUGIN, "?", subject="thing", shape=DecisionShape.TEXT)
    with pytest.raises(ValueError):
        plugin_subject("demo", "")

    decision = _plugin(DecisionShape.CONFIRM)
    assert decision.id == "plugin:demo:thing"
    assert plugin_subject("demo", "log", "S01E03") == "demo:log:S01E03"


def test_shapes_survive_a_saved_job() -> None:
    built_in = Decision(DecisionKind.RENAME, "Rename?")
    document = built_in.to_dict()
    assert document["shape"] == "confirm"
    assert Decision.from_dict(document) == built_in

    plugin = _plugin(DecisionShape.MULTI, options=("a", "b"))
    assert Decision.from_dict(plugin.to_dict()) == plugin


def test_confirm() -> None:
    decision = _plugin(DecisionShape.CONFIRM)
    assert check_answer(decision, True) is True
    assert check_answer(decision, "no") is False
    assert check_answer(decision, "Yes") is True
    with pytest.raises(AnswerError):
        check_answer(decision, "maybe")


def test_choice() -> None:
    decision = _plugin(DecisionShape.CHOICE, options=("1", "2"))
    # `--answer x=2` arrives as a number, from JSON
    assert check_answer(decision, 2) == "2"
    with pytest.raises(AnswerError, match="not one of"):
        check_answer(decision, "3")
    with pytest.raises(AnswerError):
        check_answer(decision, True)


def test_multi() -> None:
    decision = _plugin(
        DecisionShape.MULTI, options=("a", "b", "c"), context={"maximum": 2}
    )
    assert check_answer(decision, ["a", "c"]) == ["a", "c"]
    assert check_answer(decision, "a, b") == ["a", "b"]
    with pytest.raises(AnswerError, match="at most 2"):
        check_answer(decision, ["a", "b", "c"])
    with pytest.raises(AnswerError):
        check_answer(decision, ["d"])


def test_text() -> None:
    decision = _plugin(DecisionShape.TEXT)
    assert check_answer(decision, " value ") == "value"
    with pytest.raises(AnswerError):
        check_answer(decision, "")

    number = _plugin(DecisionShape.TEXT, context={"numeric": True, "optional": True})
    assert check_answer(number, "42") == 42
    assert check_answer(number, "") is None
    assert check_answer(number, False) is None
    with pytest.raises(AnswerError):
        check_answer(number, "4x")
    with pytest.raises(AnswerError):
        check_answer(number, True)


def test_fields() -> None:
    fields = [
        Field("key", "API key", FieldKind.SECRET),
        Field("root", kind=FieldKind.PATH, required=False, default="/srv"),
        Field("note", required=False),
    ]
    decision = _plugin(
        DecisionShape.FIELDS, context={"fields": [item.to_dict() for item in fields]}
    )
    assert fields_of(decision) == fields
    assert secret_fields(decision) == {"key"}
    assert check_answer(decision, {"key": "abc"}) == {"key": "abc", "root": "/srv"}
    with pytest.raises(AnswerError, match="API key is needed"):
        check_answer(decision, {"root": "/x"})
    with pytest.raises(AnswerError, match="No such field"):
        check_answer(decision, {"key": "abc", "other": "1"})
    with pytest.raises(AnswerError):
        check_answer(decision, "abc")


def test_prompt_tokens_may_be_left_empty() -> None:
    decision = Decision(
        DecisionKind.PROMPT_TOKENS, "Tokens", context={"tokens": ["a", "b"]}
    )
    assert check_answer(decision, {"a": 1}) == {"a": "1"}
    assert secret_fields(decision) == frozenset()


def test_mapping() -> None:
    decision = _plugin(
        DecisionShape.MAPPING,
        options=("x.flac", "y.flac"),
        context={"rows": ["track 1", "track 2"], "optional": True},
    )
    assert rows_of(decision) == ["track 1", "track 2"]
    assert check_answer(decision, {"track 1": "y.flac", "track 2": None}) == {
        "track 1": "y.flac",
        "track 2": None,
    }
    with pytest.raises(AnswerError, match="No answer for: track 2"):
        check_answer(decision, {"track 1": "x.flac"})
    with pytest.raises(AnswerError, match="track 1"):
        check_answer(decision, {"track 1": "z.flac", "track 2": None})


def test_episode_mapping_takes_season_and_episode() -> None:
    decision = Decision(
        DecisionKind.EPISODE_MAPPING, "?", context={"files": ["a.mkv", "b.mkv"]}
    )
    assert check_answer(
        decision, {"a.mkv": "S01E02", "b.mkv": {"season": 1, "episode": 3}}
    ) == {"a.mkv": {"season": 1, "episode": 2}, "b.mkv": {"season": 1, "episode": 3}}
    with pytest.raises(AnswerError, match="b.mkv"):
        check_answer(decision, {"a.mkv": "S01E02", "b.mkv": "soon"})


def test_images() -> None:
    decision = Decision(
        DecisionKind.SCREENSHOT_PICK,
        "?",
        context={"candidates": 6, "minimum": 2, "maximum": 4},
    )
    assert check_answer(decision, "auto") == "auto"
    assert check_answer(decision, [1, 3]) == "1,3"
    assert check_answer(decision, "2-4") == "2,3,4"
    with pytest.raises(AnswerError, match="at most 4"):
        check_answer(decision, "1-5")
    with pytest.raises(AnswerError):
        check_answer(decision, "9")


def test_labels_come_from_labels_or_the_legacy_context() -> None:
    legacy = Decision(
        DecisionKind.SEARCH_RESULT, "?", options=("1",), context={"1": "The Movie"}
    )
    assert label_of(legacy, "1") == "The Movie"
    labelled = _plugin(
        DecisionShape.CHOICE, options=("v1",), context={"labels": {"v1": "Version 1"}}
    )
    assert label_of(labelled, "v1") == "Version 1"
    assert label_of(labelled, "v2") == "v2"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ('"Z:\\enc\\a b.mkv"', "Z:\\enc\\a b.mkv"),
        ("'/srv/a b.mkv'", "/srv/a b.mkv"),
        ('  "/srv/a.mkv"  ', "/srv/a.mkv"),
        ('/srv/"odd".mkv', '/srv/"odd".mkv'),
        ('"half', '"half'),
    ],
)
def test_a_quoted_path_loses_its_quotes(given: str, expected: str) -> None:
    text = Decision(
        DecisionKind.PLUGIN,
        "Where?",
        subject="someplugin:encode",
        shape=DecisionShape.TEXT,
    )
    fields = Decision(
        DecisionKind.PLUGIN,
        "Where?",
        subject="someplugin:paths",
        shape=DecisionShape.FIELDS,
        context={"fields": [Field("encode", kind=FieldKind.PATH).to_dict()]},
    )

    assert check_answer(text, given) == expected
    assert check_answer(fields, {"encode": given}) == {"encode": expected}
