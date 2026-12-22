"""What a profile's name templates make of an example release.

The desktop app shows these beside each template as it is typed; this is the
same rendering, of the same two example releases, for a page that has no
templates of its own to type in. A full disc has no example: its names come
from the disc's own report.
"""

from __future__ import annotations

import re
from typing import Any

from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.tokens import FileToken, TokenSelection
from nfoforge.backend.utils import (
    example_parsed_movie_data as movie_data,
    example_parsed_series_data as series_data,
)
from nfoforge.backend.utils.filename_claims import detect_filename_claims
from nfoforge.config.models import AppConfig, ClaimSwitches
from nfoforge.config.tv_tokens import resolve_season_subfolder_token
from nfoforge.enums.token_replacer import ColonReplace, UnfilledTokenRemoval
from nfoforge.plugins.manager import PluginManager

EXAMPLE_TITLE = "Amélie & the Collector's Cut: Part 2"

EXAMPLE_FILES = {
    "movie_management": str(movie_data.EXAMPLE_FILE_NAME),
    "series_management": str(series_data.EXAMPLE_FILE_NAME_1),
}

_SERIES_FORMATS = ("standard", "daily", "anime", "dvd")


class _Renderer:
    def __init__(self, settings: AppConfig, plugins: PluginManager) -> None:
        enabled = settings.general.enable_plugins
        self.settings = settings
        self.custom_edition_info = plugins.custom_edition_info(enabled=enabled)
        self.shared: dict[str, Any] = {
            "jinja_engine": None,
            "flatten": True,
            "token_type": FileToken,
            "unfilled_token_mode": UnfilledTokenRemoval.TOKEN_ONLY,
            "releasers_name": settings.general.releasers_name,
            "title_clean_rules": settings.global_management.title_clean_rules,
            "video_dynamic_range": settings.global_management.video_dynamic_range,
            "user_tokens": {
                name: value
                for name, (value, kind) in settings.user_tokens.tokens.items()
                if TokenSelection(kind) is TokenSelection.FILE_TOKEN
            },
            "flat_filters": plugins.flat_filters(enabled=enabled),
            "custom_edition_info": self.custom_edition_info,
            "custom_cut_names": plugins.custom_cut_names(enabled=enabled),
        }

    def overrides(self, stem: str, switches: ClaimSwitches) -> dict[str, str]:
        """What the example's file name claims, with the profile's group tag
        winning over the file's own, as it does in a rename."""
        claims = detect_filename_claims([stem], switches, self.custom_edition_info)
        found = claims.as_override_tokens()
        if group := self.settings.general.release_group:
            found["release_group"] = group
        return found

    def render(
        self, data: Any, token: str, colon: ColonReplace, file_name: bool, **more: Any
    ) -> str:
        if not token.strip():
            return ""
        output = TokenReplacer(
            media_input_obj=data.EXAMPLE_MEDIA_INPUT_PAYLOAD,
            media_search_obj=data.EXAMPLE_SEARCH_PAYLOAD,
            token_string=token,
            colon_replace=colon,
            file_name_mode=file_name,
            **self.shared,
            **more,
        ).get_output()
        return output if isinstance(output, str) else ""


def name_examples(settings: AppConfig, plugins: PluginManager) -> dict[str, str]:
    """Each name setting's path, and the name it gives the example release."""
    renderer = _Renderer(settings, plugins)
    movie, series = settings.movie, settings.series
    examples: dict[str, str] = {}

    overrides = renderer.overrides(movie_data.EXAMPLE_FILE_NAME.stem, movie.claims)
    for key, token, colon, file_name in (
        ("mvr_token", movie.filename_token, movie.filename_colon_replace, True),
        ("mvr_title_token", movie.title_token, movie.title_colon_replace, False),
    ):
        examples[f"movie_management.{key}"] = renderer.render(
            movie_data, token, colon, file_name, override_tokens=overrides
        )

    numbering: dict[str, Any] = {
        "override_tokens": renderer.overrides(
            series_data.EXAMPLE_FILE_NAME_1.stem, series.claims
        ),
        "multi_episode_style": series.multi_episode_style,
        "season_number": 1,
    }
    for name in _SERIES_FORMATS:
        for kind, colon, file_name in (
            ("episode", series.filename_colon_replace, True),
            ("title", series.title_colon_replace, False),
        ):
            examples[f"series_management.tvr_{name}_{kind}_token"] = renderer.render(
                series_data,
                getattr(series, f"{name}_{kind}_token"),
                colon,
                file_name,
                season_end=1,
                episode_number=1,
                **numbering,
            )
    # a pack of three seasons, and the folder of one of them
    for key, token, season_end in (
        ("season_folder", series.season_folder_token, 3),
        (
            "season_subfolder",
            resolve_season_subfolder_token(
                series.season_subfolder_token, series.season_folder_token
            ),
            1,
        ),
    ):
        examples[f"series_management.tvr_{key}_token"] = renderer.render(
            series_data,
            token,
            series.filename_colon_replace,
            True,
            append_suffix=False,
            season_end=season_end,
            episode_number=None,
            **numbering,
        )
    return examples


def clean_title(settings: AppConfig, title: str) -> str:
    """`title` as the clean-up rules leave it (`title_clean`)."""
    rules = settings.global_management.title_clean_rules
    try:
        return TokenReplacer._title_formatting_cleaned(title, rules).strip()
    except re.error as error:
        return f"({error})"
