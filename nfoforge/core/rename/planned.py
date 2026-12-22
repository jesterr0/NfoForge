"""A rename that is settled but not carried out yet.

A run that is reviewed before its upload renames nothing until the review is
answered. Until then `MediaInputPayload.rename_plan` holds the rename and the
payload keeps naming the files where they are, so everything that opens them
(screenshots, saving the job) works as ever. What depends on the names --
duplicate checks, titles, NFOs -- runs inside `planned_names`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import copy

from nfoforge.backend.utils.media_info_utils import planned_mediainfo_names
from nfoforge.payloads.media_inputs import MediaInputPayload


@contextmanager
def planned_names(media_input: MediaInputPayload) -> Iterator[None]:
    """Name every path in `media_input` as its held rename will.

    The payload is changed in place, and put back at the end, because the
    template engine and plugins hold on to the object. Nothing may open the
    release's files inside: they are not there yet. MediaInfo text is read
    from where they are, and says where they will be. Does nothing without a
    held rename.
    """
    plan = media_input.rename_plan
    if plan is None:
        yield
        return

    input_path, input_kind = media_input.input_path, media_input.input_kind
    files, discs = list(media_input.file_list), list(media_input.discs)
    mediainfo = media_input.file_list_mediainfo
    episodes, pair = media_input.series_episode_map, media_input.comparison_pair
    # both are read off the disk, which knows nothing of the new names
    is_directory = media_input.input_is_directory()
    available = media_input.source_available()

    try:
        media_input.input_kind = "directory" if is_directory else "file"
        media_input.planned_source_available = available
        media_input.discs[:] = copy.deepcopy(discs)  # they are moved in place
        media_input.remap_paths(plan.final_path)
        if input_path is not None:
            media_input.input_path = plan.final_path(input_path)
        moved = {
            new: old
            for old, new in zip(files, media_input.file_list, strict=True)
            if new != old
        }
        if pair is not None and media_input.comparison_pair is not None:
            for old, new in zip(pair[:2], media_input.comparison_pair[:2], strict=True):
                if new != old:
                    moved[new] = old
        with planned_mediainfo_names(moved):
            yield
    finally:
        media_input.planned_source_available = None
        media_input.input_path = input_path
        media_input.input_kind = input_kind
        media_input.file_list[:] = files
        media_input.discs[:] = discs
        media_input.file_list_mediainfo = mediainfo
        media_input.series_episode_map = episodes
        media_input.comparison_pair = pair
