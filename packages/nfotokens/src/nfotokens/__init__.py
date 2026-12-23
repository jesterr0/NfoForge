"""Name video releases and fill in NFO templates.

    from nfotokens import open_release

    release = open_release("Movie.2024.1080p.BluRay.x264-GRP.mkv")
    release.file_name("{title_clean} {release_year} {resolution} {video_codec}")
    release.render("{{ title }} ({{ release_year }})")

`TokenReplacer` is the engine under it, for a program that has its own idea of
what a release is.
"""

from nfotokens.errors import NfoTokensError
from nfotokens.media import MediaInput
from nfotokens.options import (
    Credits,
    Episode,
    Images,
    Output,
    Overrides,
    Program,
    Rules,
)
from nfotokens.release import Release, open_release, template_engine
from nfotokens.replacer import TokenReplacer
from nfotokens.search import MediaSearch
from nfotokens.tokens import FileToken, NfoToken, Tokens
from nfotokens.version import __version__

__all__ = (
    "Credits",
    "Episode",
    "FileToken",
    "Images",
    "MediaInput",
    "MediaSearch",
    "NfoToken",
    "NfoTokensError",
    "Output",
    "Overrides",
    "Program",
    "Release",
    "Rules",
    "TokenReplacer",
    "Tokens",
    "__version__",
    "open_release",
    "template_engine",
)
