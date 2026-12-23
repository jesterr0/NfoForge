"""`nfoforge trackers` and `nfoforge presets`."""

import io
from pathlib import Path

import pytest
import tomlkit

from nfoforge.cli.exit_codes import ExitCode
from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.logger.nfo_forge_logger import LOG


@pytest.fixture(autouse=True)
def profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )
    beside = tmp_path / "beside_the_executable"
    beside.mkdir()
    monkeypatch.setattr("nfoforge.config.layout_apply.CURRENT_DIR", beside)
    _run("setup", "--no-import")
    return default_paths().user_configs / "config.toml"


def _run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(["--no-input", *argv], out, err)
    return code, out.getvalue(), err.getvalue()


def _edit(path: Path, change: dict[str, object]) -> None:
    document = tomlkit.parse(path.read_text(encoding="utf-8"))
    for dotted, value in change.items():
        *tables, key = dotted.split(".")
        table = document
        for name in tables:
            table = table.setdefault(name, tomlkit.table())
        table[key] = value
    path.write_text(tomlkit.dumps(document), encoding="utf-8")


def _row(out: str, code: str) -> list[str]:
    return next(line.split() for line in out.splitlines() if line.startswith(code))


def test_trackers_lists_each_with_its_code_and_setup(profile: Path) -> None:
    _edit(
        profile,
        {
            "tracker.aither.api_key": "secret",
            "tracker.aither.announce_url": "https://aither.cc/announce/secret",
            "tracker.aither.nfo_template": "mine",
            "tracker.torrent_leech.upload_enabled": False,
        },
    )

    code, out, _err = _run("trackers")

    assert code == ExitCode.OK
    assert _row(out, "ATH") == ["ATH", "Aither", "on", "set", "mine"]
    assert _row(out, "TL") == ["TL", "TorrentLeech", "off", "none", "-"]
    assert "--trackers ATH" in out
    assert "secret" not in out


def test_an_announce_url_is_only_needed_where_the_torrent_is_not_returned(
    profile: Path,
) -> None:
    _edit(
        profile,
        {
            "tracker.aither.api_key": "secret",
            "tracker.speedapp.api_token": "secret",
            "tracker.beyond_hd.api_key": "secret",
        },
    )

    _code, out, _err = _run("trackers")

    assert "set" in _row(out, "ATH")
    assert "set" in _row(out, "SPD")
    assert "set" not in _row(out, "BHD")


def test_presets_says_how_to_add_one_when_there_are_none() -> None:
    code, out, _err = _run("presets")

    assert code == ExitCode.OK
    assert "No presets" in out


def test_presets_lists_only_what_each_sets(profile: Path) -> None:
    _edit(
        profile,
        {
            "presets.encode.trackers": ["beyondhd", "nope"],
            "presets.encode.rename": True,
            "presets.encode.token_overrides": {"edition": "Directors Cut"},
            "presets.empty.trackers": [],
        },
    )

    code, out, _err = _run("presets")

    assert code == ExitCode.OK
    assert "  trackers:        BHD, nope (unknown)\n" in out
    assert "  rename:          true\n" in out
    assert "  token_overrides: edition=Directors Cut\n" in out
    assert "image_host" not in out
    assert "empty\n  (sets nothing)" in out


def test_a_command_logs_at_the_level_of_its_profile(
    monkeypatch: pytest.MonkeyPatch, profile: Path
) -> None:
    monkeypatch.setattr(LOG, "to_console", False)
    _edit(profile, {"general.log_level": "ERROR"})
    _run("trackers")
    assert LOG.logger.level == 40
