"""Shared anime detection for the release being processed.

Lives here rather than in `process.py` because `token_replacer.py` needs it
too, and `process.py` imports `TokenReplacer` -- importing back the other way
would be circular.
"""

from nfotokens.enums import EpisodeFormat
from nfotokens.media import MediaInput
from nfotokens.search import MediaSearch


def is_anime_release(media_input: MediaInput, media_search: MediaSearch) -> bool:
    """Return whether confirmed metadata or user-selected mapping marks anime."""
    return bool(
        media_search.anilist_id
        or media_search.anilist_data
        or media_input.series_episode_format is EpisodeFormat.ANIME_ABSOLUTE
    )
