"""Schema 15 gives user tokens a description."""

from pathlib import Path
import shutil

from nfoforge.config.config import ConfigManager
from nfoforge.config.migrations import migrate_v14_to_v15
from tests.repo_paths import build_app_paths

FIXTURE = Path(__file__).parent / "fixtures" / "schema14_config.toml"


def test_a_token_gets_a_blank_description() -> None:
    document, unmapped = migrate_v14_to_v15(
        {
            "schema_version": 14,
            "general": {"timeout": 9},
            "user_tokens": {"tokens": {"usr_a": ["x", "FileToken"], "usr_b": "odd"}},
        },
        None,
    )
    assert not unmapped
    assert document["schema_version"] == 15
    assert document["general"] == {"timeout": 9}
    tokens = document["user_tokens"]["tokens"]
    assert tokens == {"usr_a": ["x", "FileToken", ""], "usr_b": "odd"}


def test_a_schema_14_profile_loads_and_keeps_what_is_written(tmp_path: Path) -> None:
    paths = build_app_paths(tmp_path)
    ConfigManager("main", paths)
    shutil.copy(FIXTURE, paths.user_configs / "old.toml")

    manager = ConfigManager("old", paths)
    settings = manager.settings
    assert settings.user_tokens.tokens["usr_sig"][0] == "Thanks"
    assert settings.user_tokens.describe("usr_sig") == "User Token"
    assert settings.general.review_uploads

    settings.user_tokens.descriptions["usr_sig"] = "Ends every NFO"
    settings.general.review_uploads = False
    manager.save()
    again = ConfigManager("old", paths, read_only=True).settings
    assert again.user_tokens.describe("usr_sig") == "Ends every NFO"
    assert not again.general.review_uploads
