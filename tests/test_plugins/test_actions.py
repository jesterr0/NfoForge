"""A plugin's own buttons."""

from typing import Any

import pytest

from nfoforge.exceptions import PluginError
from nfoforge.plugins.api import PluginAction, PluginDefinition
from nfoforge.plugins.manager import PluginExecutionError, PluginManager

CONFIG: Any = object()


def _manager(actions: Any) -> PluginManager:
    manager = PluginManager()
    manager.register(
        "example",
        PluginDefinition(
            display_name="Example",
            version="1",
            token_replacer=lambda _request: None,
            actions=actions,
        ),
        "test",
    )
    return manager


def test_an_action_gets_the_config_and_says_what_it_did() -> None:
    given: list[object] = []

    def run(config: object) -> str:
        given.append(config)
        return "Signed out."

    manager = _manager([PluginAction("sign-out", "Sign out", run)])
    assert manager.run_action("example", "sign-out", CONFIG) == "Signed out."
    assert given == [CONFIG]
    for plugin, action in (("example", "other"), ("other", "sign-out")):
        with pytest.raises(PluginError, match="has no action"):
            manager.run_action(plugin, action, CONFIG)


def test_an_action_that_fails_says_why() -> None:
    def run(_config: object) -> str:
        raise OSError("the disk is full")

    manager = _manager([PluginAction("clear", "Clear", run)])
    with pytest.raises(PluginExecutionError, match="the disk is full"):
        manager.run_action("example", "clear", CONFIG)


@pytest.mark.parametrize(
    ("actions", "reason"),
    [
        ("text", "must be a sequence"),
        (["sign-out"], "must be PluginAction"),
        ([PluginAction("a", "A", "run")], "must be PluginAction"),  # type: ignore[arg-type]
        ([PluginAction("a/b", "A", str)], "lowercase"),
        ([PluginAction("a", " ", str)], "needs a label"),
        ([PluginAction("a", "A", str), PluginAction("a", "B", str)], "twice"),
    ],
)
def test_bad_actions_are_refused(actions: Any, reason: str) -> None:
    with pytest.raises(PluginError, match=reason):
        _manager(actions)
