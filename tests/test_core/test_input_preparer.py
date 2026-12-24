"""A plugin reading a run's input itself."""

# the engine tests' fixtures are imported, then taken as arguments
# ruff: noqa: F811

from pathlib import Path
from typing import Any

import pytest

from nfoforge.backend.jobs import load_job
from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.answers import Field, FieldKind
from nfoforge.core.workflow.decisions import (
    Decision,
    DecisionKind,
    DecisionShape,
    plugin_subject,
)
from nfoforge.core.workflow.events import LogLine
from nfoforge.core.workflow.stages import Stage
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.exceptions import PluginError
from nfoforge.plugins.api import (
    InputPrepareRequest,
    PluginDefinition,
    PluginInputError,
)
from nfoforge.plugins.manager import resolve_input_preparer
from tests.test_core.test_workflow_engine import (  # noqa: F401 (fixtures)
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    _workflow,
    config,
    movie,
)

PLUGIN_ID = "demo-input"


def _use_plugin(config: ConfigManager, **definition: Any) -> None:
    config.settings.general.enable_plugins = True
    config.settings.plugins.wizard_page = PLUGIN_ID
    config.plugin_manager.register(
        PLUGIN_ID,
        PluginDefinition(display_name="Demo Input", version="1.0", **definition),
        "test",
    )


def _version_question(request: InputPrepareRequest) -> Decision:
    return Decision(
        DecisionKind.PLUGIN,
        "Which version?",
        subject=plugin_subject(PLUGIN_ID, "version"),
        shape=DecisionShape.CHOICE,
        options=("v1", "v2"),
        context={"folder": str(request.path)},
    )


class Preparer:
    """Finds the release in `plugin_options["release"]`, after asking."""

    def __init__(self) -> None:
        self.calls = 0
        self.answers: list[Any] = []

    def __call__(self, request: InputPrepareRequest) -> None:
        self.calls += 1
        self.answers.append(request.ask(_version_question(request)))
        media_input = request.context.media_input
        release = Path(request.plugin_options["release"])
        media_input.input_path = release
        media_input.file_list[:] = [release]
        request.log("found it")


def test_a_plugin_prepares_the_input_and_asks_through_the_run(
    config: ConfigManager, movie: Path
) -> None:
    preparer = Preparer()
    _use_plugin(config, input_preparer=preparer)
    process = FakeProcess()
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), process)
    # the path is the plugin's to read: here a folder holding no video
    request = _request(movie.parent.parent, plugin_options={"release": str(movie)})

    result = workflow.start(request, {"plugin:demo-input:version": "v2"})

    assert result.state is JobState.COMPLETE, result.error
    assert preparer.answers == ["v2"]
    assert process.uploaded


def test_a_plugin_question_stops_a_safe_run_and_resumes(
    config: ConfigManager, movie: Path
) -> None:
    preparer = Preparer()
    _use_plugin(config, input_preparer=preparer)
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), FakeProcess())
    request = _request(
        movie, mode=AutomationMode.SAFE, plugin_options={"release": str(movie)}
    )

    waiting = workflow.start(request)

    assert waiting.state is JobState.WAITING_FOR_INPUT
    assert waiting.decision is not None
    assert waiting.decision.id == "plugin:demo-input:version"
    assert waiting.job_path is not None
    saved = load_job(waiting.job_path)
    assert saved.request is not None
    assert saved.request["plugin_options"] == {"release": str(movie)}

    done = workflow.resume(waiting.job_path, {"plugin:demo-input:version": "v1"})

    assert done.state is JobState.COMPLETE, done.error
    assert preparer.answers == ["v1"]


def test_an_answer_that_does_not_fit_refuses_at_the_question(
    config: ConfigManager, movie: Path
) -> None:
    _use_plugin(config, input_preparer=Preparer())
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), FakeProcess())
    request = _request(movie, plugin_options={"release": str(movie)})

    result = workflow.start(request, {"plugin:demo-input:version": "v9"})

    assert result.state is JobState.FAILED
    assert result.stage is Stage.INPUT
    assert result.decision is not None
    assert "--answer plugin:demo-input:version=VALUE" in (result.error or "")


def test_a_plugin_without_a_preparer_is_refused_before_any_work(
    config: ConfigManager, movie: Path
) -> None:
    _use_plugin(config, jinja2_filters={"shout": str.upper})
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), FakeProcess())

    result = workflow.start(_request(movie))

    assert result.state is JobState.FAILED
    assert "Demo Input" in (result.error or "")
    assert "does not prepare input" in (result.error or "")
    assert result.job_path is None


def test_a_missing_input_plugin_is_refused(config: ConfigManager, movie: Path) -> None:
    config.settings.general.enable_plugins = True
    config.settings.plugins.wizard_page = "gone"
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), FakeProcess())

    result = workflow.start(_request(movie))

    assert result.state is JobState.FAILED
    assert "'gone' is not loaded" in (result.error or "")


def test_disabled_plugins_read_the_input_the_built_in_way(
    config: ConfigManager, movie: Path
) -> None:
    preparer = Preparer()
    _use_plugin(config, input_preparer=preparer)
    config.settings.general.enable_plugins = False
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), FakeProcess())

    result = workflow.start(_request(movie))

    assert result.state is JobState.COMPLETE, result.error
    assert preparer.calls == 0


def test_a_plugin_error_fails_the_run_naming_the_plugin(
    config: ConfigManager, movie: Path
) -> None:
    def refuses(_request: InputPrepareRequest) -> None:
        raise PluginInputError("no log for S01E03")

    def breaks(_request: InputPrepareRequest) -> None:
        raise KeyError("boom")

    def finds_nothing(_request: InputPrepareRequest) -> None:
        return None

    for preparer, message in (
        (refuses, "Demo Input: no log for S01E03"),
        (breaks, "Demo Input failed to prepare the input"),
        (finds_nothing, "Demo Input found no files"),
    ):
        config.plugin_manager._records.pop(PLUGIN_ID, None)
        _use_plugin(config, input_preparer=preparer)
        workflow, _sink = _workflow(
            config, FakeSearch({"42": _row("42")}), FakeProcess()
        )
        result = workflow.start(_request(movie))
        assert result.state is JobState.FAILED
        assert message in (result.error or "")


def test_a_secret_answer_is_never_saved_with_the_job(
    config: ConfigManager, movie: Path
) -> None:
    def asks_for_a_key(request: InputPrepareRequest) -> None:
        request.ask(
            Decision(
                DecisionKind.PLUGIN,
                "API key?",
                subject=plugin_subject(PLUGIN_ID, "auth"),
                shape=DecisionShape.FIELDS,
                context={"fields": [Field("key", kind=FieldKind.SECRET).to_dict()]},
            )
        )
        request.context.media_input.file_list[:] = [movie]
        request.ask(_version_question(request))

    _use_plugin(config, input_preparer=asks_for_a_key)
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), FakeProcess())
    request = _request(movie, mode=AutomationMode.SAFE)

    waiting = workflow.start(request, {"plugin:demo-input:auth": {"key": "hunter2"}})

    assert waiting.state is JobState.WAITING_FOR_INPUT
    assert waiting.job_path is not None
    text = "".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in waiting.job_path.rglob("*")
        if path.is_file()
    )
    assert "hunter2" not in text


def test_a_preparer_can_be_named_by_string() -> None:
    from nfoforge.core.workflow import answers

    preparer = resolve_input_preparer("nfoforge.core.workflow.answers:check_answer")
    assert preparer is answers.check_answer
    with pytest.raises(PluginError, match="cannot be loaded"):
        resolve_input_preparer("tests.nowhere:thing")
    with pytest.raises(PluginError, match="package.module:function"):
        resolve_input_preparer("not a reference")


def test_work_folders_without_an_input_plugin_are_warned_about(
    config: ConfigManager, movie: Path
) -> None:
    def warnings() -> list[str]:
        workflow, sink = _workflow(
            config, FakeSearch({"42": _row("42")}), FakeProcess()
        )
        workflow.start(_request(movie.parent))
        return [
            event.message
            for event in sink.of(LogLine)
            if "no input plugin" in event.message
        ]

    assert warnings() == []
    (movie.parent / f"{movie.name}_tmp").mkdir()
    [warning] = warnings()
    assert str(movie.parent) in warning
