"""The token engine left for `nfotokens`; plugins built before still load."""

from importlib import import_module
import logging
import subprocess
import sys

import pytest

import nfoforge
from nfoforge._moved import MOVED
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.logger.nfo_forge_logger import LOG
import nfotokens

assert nfoforge


@pytest.mark.parametrize(("old", "new"), MOVED.items())
def test_the_old_name_is_the_same_module(old: str, new: str) -> None:
    assert import_module(old) is import_module(new)


def test_the_ways_a_plugin_imports_them() -> None:
    """In a Python that has imported nothing yet, as a plugin finds it."""
    code = (
        "from nfoforge.backend.tokens import Tokens\n"
        "from nfoforge.backend.utils import language\n"
        "import nfoforge.core.disc.model as model\n"
        "from nfotokens.tokens import Tokens as Same\n"
        "assert Tokens is Same\n"
        "assert language.__name__ == 'nfotokens.utils.language'\n"
        "assert model.Disc\n"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_nfoforge_uses_the_engine_itself() -> None:
    assert issubclass(TokenReplacer, nfotokens.TokenReplacer)


def test_the_engines_log_goes_to_nfoforges(monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[str] = []
    monkeypatch.setattr(LOG, "warning", lambda _source, message: said.append(message))
    logging.getLogger("nfotokens").warning("something odd")
    assert said == ["something odd"]
