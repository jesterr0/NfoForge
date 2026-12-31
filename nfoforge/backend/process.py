import asyncio
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from html import escape
from pathlib import Path
import shutil
import time
import traceback
from types import MappingProxyType
from typing import Any, TypeVar

from tenacity import Retrying, retry_if_exception, stop_after_attempt
from tenacity.wait import wait_exponential
from torf import Torrent

from nfoforge.backend.graphs import GRAPHS_DIR_NAME, Graph, graphs_in, make_graphs
from nfoforge.backend.image_host_uploading.base_image_host import (
    BaseImageHostUploader,
    ImageUploadRequest,
)
from nfoforge.backend.image_host_uploading.chevereto_v3 import CheveretoV3Uploader
from nfoforge.backend.image_host_uploading.chevereto_v4 import CheveretoV4Uploader
from nfoforge.backend.image_host_uploading.img_box import ImageBoxUploader
from nfoforge.backend.image_host_uploading.img_downloader import ImageDownloader
from nfoforge.backend.image_host_uploading.img_uploader import (
    ImageUploader,
    assert_all_images_uploaded,
)
from nfoforge.backend.image_host_uploading.imgbb import ImageBBUploader
from nfoforge.backend.image_host_uploading.lensdump import LensdumpUploader
from nfoforge.backend.image_host_uploading.onlyimage import OnlyImageUploader
from nfoforge.backend.image_host_uploading.pixhost import PixhostUploader
from nfoforge.backend.jobs.assets import template_fingerprint
from nfoforge.backend.template_selector import TemplateSelectorBackEnd
from nfoforge.backend.token_replacer import TokenReplacer
from nfoforge.backend.torrent_clients.deluge import DelugeClient
from nfoforge.backend.torrent_clients.qbittorrent import QBittorrentClient, Seeding
from nfoforge.backend.torrent_clients.qbittorrent.save_path import (
    resolve_qbittorrent_save_path,
)
from nfoforge.backend.torrent_clients.rtorrent import RTorrentClient
from nfoforge.backend.torrent_clients.transmission import TransmissionClient
from nfoforge.backend.torrents import (
    BASE_TORRENT_SUFFIX,
    clone_torrent,
    content_size,
    generate_torrent,
    mkbrr_generate_torrent,
    neutralize_base,
    piece_exponent,
    write_torrent,
)
from nfoforge.backend.trackers import (
    AitherSearch,
    BHDSearch,
    BlutopiaSearch,
    DarkPeersSearch,
    FearNoPeerSearch,
    HDBSearch,
    HunoSearch,
    LSTSearch,
    OnlyEncodesSearch,
    PTPSearch,
    ReelFlixSearch,
    SeedPoolSearch,
    ShareIslandSearch,
    TLSearch,
    UploadCXSearch,
    UTPSearch,
    YuSceneSearch,
    aither_uploader,
    bhd_uploader,
    blu_uploader,
    dp_uploader,
    fnp_uploader,
    hdb_uploader,
    huno_uploader,
    lst_uploader,
    oe_uploader,
    ptp_uploader,
    rf_uploader,
    shri_uploader,
    sp_uploader,
    tl_upload,
    ulcx_uploader,
    utp_uploader,
    yus_uploader,
)
from nfoforge.backend.trackers.anthelion import Anthelion
from nfoforge.backend.trackers.health import ensure_tracker_health
from nfoforge.backend.trackers.media_support import (
    UNIT3D_TRACKERS,
    UNSUPPORTED_SERIES_TRACKERS,
    disc_refusal,
    supports_disc,
)
from nfoforge.backend.trackers.passthepopcorn import TwoFactorPrompt
from nfoforge.backend.trackers.speedapp import SpeedApp
from nfoforge.backend.trackers.title_render import normalise_title, render_tracker_title
from nfoforge.backend.trackers.title_rules import TITLE_RULES, ReleaseProperties
from nfoforge.backend.trackers.unit3d_base import Unit3dBaseSearch
from nfoforge.backend.trackers.utils import format_image_tag
from nfoforge.backend.upload_retry import (
    IMAGE_UPLOAD_ATTEMPTS,
    RETRY_ATTEMPTS,
    ImageRetryAction,
    ImageRetryDecision,
    ImageUploadFailure,
    TrackerRunOutcome,
    TrumpPrompt,
    UploadFailure,
    UploadFailurePhase,
    UploadRetryAction,
)
from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.file_utilities import release_stem
from nfoforge.backend.utils.hdr_identity import resolve_hdr_identity
from nfoforge.backend.utils.image_optimizer import MultiProcessImageOptimizer
from nfoforge.backend.utils.images import (
    format_image_data_to_comparison,
    format_image_data_to_str,
    get_parity_images,
    get_parity_images_to_str,
)
from nfoforge.backend.utils.stand_in_images import (
    fill_stand_ins,
    stand_in_graph,
    stand_in_image,
    stand_ins_in,
)
from nfoforge.config.config import ConfigManager
from nfoforge.config.tv_tokens import get_tvr_title_token
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.disc import DiscRelease, detect_region, disc_release
from nfoforge.core.release_checks import (
    TRACKER_GENRES,
    TRACKER_REQUESTS,
    is_scene_release,
    release_groups,
)
from nfoforge.core.signals import ErrorSignal
from nfoforge.enums.image_host import ImageHost, ImageSource
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.multi_episode_style import MultiEpisodeStyle
from nfoforge.enums.token_replacer import ColonReplace, UnfilledTokenRemoval
from nfoforge.enums.torrent_client import TorrentClientSelection
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.enums.upload_process import RunPhase
from nfoforge.exceptions import (
    ImageHostError,
    PluginExecutionError,
    ProcessCancelled,
    ProcessError,
    TrackerError,
)
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.packages.custom_types import (
    DISABLED_HOST,
    ImageHostRef,
    ImageUploadData,
    ImageUploadFromTo,
)
from nfoforge.payloads.image_hosts import CheveretoV3Payload, CheveretoV4Payload
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.payloads.series import (
    SeriesReleaseInfo,
    build_series_release_info,
    describe_missing_upload_fields,
)
from nfoforge.payloads.tracker_search_result import TrackerSearchResult
from nfoforge.payloads.watch_folder import WatchFolder
from nfoforge.plugins.api import (
    DuplicateCheckRequest,
    PostUploadOutcome,
    PostUploadRequest,
    PreUploadDecision,
    PreUploadRequest,
    TokenReplaceRequest,
    UploadReporter,
)
from nfoforge.utils.secret_redaction import scrub_secrets
from nfotokens.tokens import FileToken, TokenSelection
from nfotokens.utils.anime import is_anime_release
from nfotokens.utils.filename_claims import detect_filename_claims
from nfotokens.utils.media_info_utils import MinimalMediaInfo
from nfotokens.utils.token_utils import get_prompt_tokens
from nfotokens.utils.tvdb_episodes import season_episode_numbers

PayloadT = TypeVar("PayloadT", bound=CheveretoV3Payload | CheveretoV4Payload)


# how long an upload waits for qBittorrent to check the files it seeds: a whole
# release has to be read, but the run holds up the next one
SEEDING_WAIT_SECONDS = 120
# a big one on slow disks takes longer, so it gets the time to be read at this
# speed, up to the longest wait
SEEDING_CHECK_BYTES_PER_SECOND = 50_000_000
SEEDING_LONGEST_WAIT_SECONDS = 30 * 60
SEEDING_SETTLE_SECONDS = 8
SEEDING_POLL_SECONDS = 2


def _media_source_available(media_input: Any) -> bool:
    """Report source availability while remaining compatible with test stubs."""
    checker = getattr(media_input, "source_available", None)
    return bool(checker()) if callable(checker) else True


def _usable_uploads(
    images: Mapping[int, ImageUploadData] | None,
) -> dict[int, ImageUploadData]:
    """The entries that actually carry a URL.

    A failed upload is recorded as `ImageUploadData(None, None)`, which by
    shape alone is indistinguishable from a successful one. Handing such a
    record back as "already uploaded" is what put three blank images on three
    trackers, so nothing without a URL survives this.
    """
    if not images:
        return {}
    return {index: data for index, data in images.items() if data.url}


def _expected_image_count(context: ProcessingContext) -> int | None:
    """How many screenshots this run is working with, where it can tell.

    None means nothing on disk and no URLs -- an archive restored without its
    images. Such a run cannot count what it is missing, so whatever it carries
    is as complete as it will get.
    """
    for source in (context.shared_data.loaded_images, context.shared_data.url_data):
        if source:
            return len(source)
    return None


def upload_disc_release(context: ProcessingContext) -> DiscRelease | None:
    """What trackers are told about the disc, or `None` for loose files.

    Region and distributor are the user's override when one is set -- a
    blank one included, which means "none" -- else the detected region.
    """
    media_input = context.media_input
    if not media_input.discs:
        return None
    disc = media_input.discs[0]
    primary = media_input.primary_media_file()
    mediainfo = media_input.get_mediainfo(primary) if primary else None
    overrides = context.shared_data.dynamic_data.get("override_tokens") or {}
    region = overrides.get("region")
    if region is None:
        region = detect_region(disc, media_input.release_name())
    return disc_release(
        disc,
        mediainfo,
        region=str(region),
        distributor=str(overrides.get("distributor") or ""),
    )


class ProcessBackEnd:
    nfo_templates: Mapping[TrackerSelection, str] = MappingProxyType({})
    """One run's own NFO templates, over the profile's."""

    confirm_trump: TrumpPrompt | None = None
    """Asks if a release is a trump of the one in its slot. `None` means nobody
    can be asked, and then it never is one."""

    def __init__(
        self,
        config: ConfigManager,
        *,
        prompt_2fa: TwoFactorPrompt | None = None,
    ) -> None:
        self.config = config
        # Asks for a PassThePopcorn 2FA code when the stored TOTP secret's code
        # is rejected. `None` means nobody can be asked, and the upload fails.
        self.prompt_2fa = prompt_2fa
        # Upload without handing torrents to any configured client.
        self.skip_injection = False
        self.upload_overrides: Mapping[TrackerSelection, bool] = {}
        """Whether this run uploads to a tracker, over what the profile says."""
        self.template_selector_be = TemplateSelectorBackEnd()
        self.template_selector_be.load_templates()

        # callables for progress
        self.progress_bar_cb: Callable[[float], None] | None = None

        # clients
        self.qbit_client: QBittorrentClient | None = None
        # what this run handed to qBittorrent: each tracker's torrent file
        self._qbit_torrents: dict[str, Path] = {}
        self.deluge_client: DelugeClient | None = None
        self.rtorrent_client: RTorrentClient | None = None
        self.transmission_client: TransmissionClient | None = None
        self.watch_folder_counter = 0
        self.clients_can_logout = (self.qbit_client, self.deluge_client)

    def _nfo_template(self, tracker: str | TrackerSelection) -> str | None:
        """The name of the NFO template `tracker` is given."""
        selection = TrackerSelection(tracker)
        return (
            self.nfo_templates.get(selection)
            or self.config.settings.trackers.by_selection()[selection].nfo_template
        )

    def unresolved_prompt_tokens(
        self, trackers: Iterable[str | TrackerSelection], answered: Mapping[str, str]
    ) -> list[str]:
        """The `prompt_*` tokens these trackers' NFO templates ask for that
        `answered` does not cover, in template order, without repeats."""
        all_prompt_tokens: list[str] = []
        for tracker_name in trackers:
            template_name = self._nfo_template(tracker_name)
            # An unassigned template is a legitimate state -- the tracker
            # simply uploads without an NFO. Reading one by an empty name is
            # not: `read_template` treats that as a programmer error and raises.
            if not template_name:
                continue
            nfo_template = self.template_selector_be.read_template(name=template_name)
            if nfo_template:
                all_prompt_tokens.extend(get_prompt_tokens(nfo_template))
        return [
            token for token in dict.fromkeys(all_prompt_tokens) if token not in answered
        ]

    def _seed_claim_overrides(self, context: ProcessingContext) -> None:
        """Run stage 1 for a run that did not rename.

        Renaming is optional (`mvr_enabled`/`tvr_enabled`), and with it off
        a run goes straight past the stage that detects claims and
        populates the overrides. Nothing else did it, so the NFO and the
        tracker titles rendered as though the filenames claimed nothing --
        every claim token empty, including the group.

        Detection belongs to the run rather than to one page, so it happens
        here for any path that reaches processing without it. The switches
        still govern: a category the user turned off is not detected, which
        is the whole point of it being a switch.

        A run that *did* rename is left alone. Its overrides
        are the user's stage-2 decisions, and a blank there is one of them.
        """
        if context.shared_data.dynamic_data.get("override_tokens") is not None:
            return

        file_list = context.media_input.file_list
        if not file_list:
            return

        claims = detect_filename_claims(
            [path.stem for path in file_list],
            self.config.settings.series.claims
            if context.media_input.media_type is MediaType.SERIES
            else self.config.settings.movie.claims,
            context.custom_edition_info,
        )
        context.shared_data.dynamic_data["override_tokens"] = (
            claims.as_override_tokens()
        )

    async def dupe_checks(
        self,
        processing_queue: list[TrackerSelection],
        media_input_payload: MediaInputPayload,
        media_search_payload: MediaSearchPayload,
        *,
        context: ProcessingContext | None = None,
    ) -> dict[
        TrackerSelection, tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]
    ]:
        tasks = []
        release_info = build_series_release_info(media_input_payload)
        for tracker_sel in processing_queue:
            if release_info.is_series and tracker_sel in UNSUPPORTED_SERIES_TRACKERS:
                tasks.append(
                    self._unsupported_series_tracker_dupe(
                        tracker_sel=tracker_sel,
                    )
                )
                continue
            file_input = media_input_payload.require_first_file()
            search_input = release_info.search_path or file_input
            if media_input_payload.is_disc():
                # a disc's clips are named alike on every disc ("00004.m2ts"),
                # so it is searched for by its folder
                search_input = media_input_payload.release_name_path() or search_input
            if tracker_sel is TrackerSelection.TORRENT_LEECH:
                tasks.append(
                    self._dupe_tl(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.BEYOND_HD:
                tasks.append(
                    self._dupe_bhd(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.PASS_THE_POPCORN:
                tasks.append(
                    self._dupe_ptp(
                        tracker_sel=tracker_sel,
                        # file_input prioritizes folder name > file since the api doesn't
                        # support directly looking for files
                        file_input=search_input,
                        media_search_payload=media_search_payload,
                    )
                )
            elif tracker_sel is TrackerSelection.REELFLIX:
                tasks.append(
                    self._dupe_rf(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.AITHER:
                tasks.append(
                    self._dupe_aither(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.HUNO:
                tasks.append(
                    self._dupe_huno(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.LST:
                tasks.append(
                    self._dupe_lst(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.DARK_PEERS:
                tasks.append(
                    self._dupe_dp(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.SHARE_ISLAND:
                tasks.append(
                    self._dupe_shri(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.UPLOAD_CX:
                tasks.append(
                    self._dupe_ulcx(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.ONLY_ENCODES:
                tasks.append(
                    self._dupe_oe(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.HDB:
                tasks.append(
                    self._dupe_hdb(
                        tracker_sel=tracker_sel,
                        file_input=search_input,
                        media_input_payload=media_input_payload,
                        media_search_payload=media_search_payload,
                    )
                )
            elif tracker_sel is TrackerSelection.BLUTOPIA:
                tasks.append(
                    self._dupe_blutopia(
                        tracker_sel=tracker_sel, file_input=search_input
                    )
                )
            elif tracker_sel is TrackerSelection.SEEDPOOL:
                tasks.append(
                    self._dupe_seedpool(
                        tracker_sel=tracker_sel, file_input=search_input
                    )
                )
            elif tracker_sel is TrackerSelection.UTOPIA:
                tasks.append(
                    self._dupe_utp(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.YU_SCENE:
                tasks.append(
                    self._dupe_yuscene(tracker_sel=tracker_sel, file_input=search_input)
                )
            elif tracker_sel is TrackerSelection.SPEEDAPP:
                tasks.append(self._dupe_speedapp(search_input, release_info, context))
            elif tracker_sel is TrackerSelection.ANTHELION:
                tasks.append(
                    self._dupe_anthelion(media_input_payload, media_search_payload)
                )
            elif tracker_sel is TrackerSelection.FEAR_NO_PEER:
                tasks.append(
                    self._dupe_fearnopeer(
                        tracker_sel=tracker_sel, file_input=search_input
                    )
                )

        async_results = await asyncio.gather(*tasks, return_exceptions=True)

        dupes: dict[
            TrackerSelection,
            tuple[TrackerSelection, bool, list[TrackerSearchResult] | str],
        ] = {}
        for tracker_sel, item in zip(processing_queue, async_results, strict=False):
            if isinstance(item, tuple) and len(item) == 3:
                dupes[TrackerSelection(tracker_sel)] = item
            elif isinstance(item, Exception):
                LOG.error(
                    LOG.LOG_SOURCE.BE,
                    "".join(
                        traceback.format_exception(type(item), item, item.__traceback__)
                    ),
                )
                dupes[tracker_sel] = (tracker_sel, False, str(item))
            else:
                dupes[tracker_sel] = (tracker_sel, False, f"Unexpected result: {item}")

        plugin_id = self.config.settings.plugins.duplicate_checker
        if self.config.settings.general.enable_plugins and plugin_id:
            mergeable = [
                tracker_sel
                for tracker_sel, (_, success, data) in dupes.items()
                if success and isinstance(data, list)
            ]
            if mergeable:
                extra_results = await asyncio.gather(
                    *(
                        self._run_duplicate_checker_plugin(
                            tracker_sel, media_input_payload, media_search_payload
                        )
                        for tracker_sel in mergeable
                    )
                )
                for tracker_sel, extra in zip(mergeable, extra_results, strict=True):
                    if not extra:
                        continue
                    _, success, data = dupes[tracker_sel]
                    if isinstance(data, list):
                        dupes[tracker_sel] = (tracker_sel, success, data + extra)

        return dupes

    async def _run_duplicate_checker_plugin(
        self,
        tracker_sel: TrackerSelection,
        media_input_payload: MediaInputPayload,
        media_search_payload: MediaSearchPayload,
    ) -> list[TrackerSearchResult]:
        """Run the configured duplicate-checker plugin for one tracker.

        Never raises: a broken or slow plugin must not affect the built-in
        dupe-check results already gathered for any tracker. Failures and
        timeouts are logged and treated as "nothing extra found".
        """
        plugin_id = self.config.settings.plugins.duplicate_checker
        if not plugin_id:
            return []
        record = self.config.plugin_manager.get(plugin_id)
        if not record or record.definition.duplicate_checker is None:
            return []
        timeout = self.config.settings.general.timeout
        try:
            result = await asyncio.to_thread(
                self.config.plugin_manager.run_duplicate_checker,
                plugin_id,
                DuplicateCheckRequest(
                    config=self.config,
                    tracker=tracker_sel,
                    media_input=media_input_payload,
                    media_search=media_search_payload,
                    timeout=timeout,
                    source_available=_media_source_available(media_input_payload),
                ),
            )
        except PluginExecutionError as error:
            LOG.error(
                LOG.LOG_SOURCE.BE,
                f"Duplicate-checker plugin failed for {tracker_sel}: {error}",
            )
            return []
        return list(result)

    async def _unsupported_series_tracker_dupe(
        self, tracker_sel: TrackerSelection
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return tracker_sel, False, f"{tracker_sel} does not support series uploads yet"

    async def _dupe_tl(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        username = self.config.settings.trackers.torrent_leech.username
        password = self.config.settings.trackers.torrent_leech.password
        if not username or not password:
            return (
                tracker_sel,
                False,
                "TL username or password missing",
            )
        try:
            tl_search = TLSearch(
                username=username,
                password=password,
                cookie_dir=self.config.paths.tracker_cookies,
                alt_2_fa_token=self.config.settings.trackers.torrent_leech.alt_2_fa_token,
                timeout=self.config.settings.general.timeout,
            ).search(file_input)
            if tl_search:
                return tracker_sel, True, tl_search
            else:
                return tracker_sel, True, []
        except Exception as e:
            return tracker_sel, False, str(e)

    async def _dupe_bhd(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        api_key = self.config.settings.trackers.beyond_hd.api_key
        rss_key = self.config.settings.trackers.beyond_hd.rss_key
        if not api_key or not rss_key:
            return (
                tracker_sel,
                False,
                "BHD API key or RSS key missing",
            )
        try:
            bhd_search = BHDSearch(
                api_key=api_key,
                rss_key=rss_key,
                timeout=self.config.settings.general.timeout,
            ).search(file_input)
            if bhd_search:
                return tracker_sel, True, bhd_search
            else:
                return tracker_sel, True, []
        except Exception as e:
            return tracker_sel, False, str(e)

    async def _dupe_ptp(
        self,
        tracker_sel: TrackerSelection,
        file_input: Path,
        media_search_payload: MediaSearchPayload,
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        api_user = self.config.settings.trackers.pass_the_popcorn.api_user
        api_key = self.config.settings.trackers.pass_the_popcorn.api_key
        title = media_search_payload.title
        year = media_search_payload.year
        imdb_id = media_search_payload.imdb_id
        if not api_user or not api_key or not title or year is None or not imdb_id:
            return (
                tracker_sel,
                False,
                "PTP API user/key or search parameters missing",
            )
        try:
            ptp_search = PTPSearch(
                api_user=api_user,
                api_key=api_key,
                timeout=self.config.settings.general.timeout,
            ).search(
                movie_title=title,
                movie_year=year,
                # a pack folder's whole name is the release name; `.stem` would
                # read its last dotted segment as an extension and drop it
                file_name=file_input.name,
                imdb_id=imdb_id,
            )
            if ptp_search:
                return tracker_sel, True, ptp_search
            else:
                return tracker_sel, True, []
        except Exception as e:
            return tracker_sel, False, str(e)

    async def _dupe_rf(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            ReelFlixSearch,
            {"api_key": self.config.settings.trackers.reelflix.api_key},
        )

    async def _dupe_aither(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            AitherSearch,
            {"api_key": self.config.settings.trackers.aither.api_key},
        )

    async def _dupe_huno(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            HunoSearch,
            {"api_key": self.config.settings.trackers.huno.api_key},
        )

    async def _dupe_lst(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            LSTSearch,
            {"api_key": self.config.settings.trackers.lst.api_key},
        )

    async def _dupe_dp(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            DarkPeersSearch,
            {"api_key": self.config.settings.trackers.dark_peers.api_key},
        )

    async def _dupe_shri(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            ShareIslandSearch,
            {"api_key": self.config.settings.trackers.share_island.api_key},
        )

    async def _dupe_ulcx(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            UploadCXSearch,
            {"api_key": self.config.settings.trackers.upload_cx.api_key},
        )

    async def _dupe_oe(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            OnlyEncodesSearch,
            {"api_key": self.config.settings.trackers.only_encodes.api_key},
        )

    async def _dupe_blutopia(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            BlutopiaSearch,
            {"api_key": self.config.settings.trackers.blutopia.api_key},
        )

    async def _dupe_seedpool(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            SeedPoolSearch,
            {"api_key": self.config.settings.trackers.seedpool.api_key},
        )

    async def _dupe_utp(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            UTPSearch,
            {"api_key": self.config.settings.trackers.utp.api_key},
        )

    async def _dupe_yuscene(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            YuSceneSearch,
            {"api_key": self.config.settings.trackers.yuscene.api_key},
        )

    async def _dupe_speedapp(
        self,
        search_input: Path,
        release_info: SeriesReleaseInfo,
        context: ProcessingContext | None,
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        tracker = TrackerSelection.SPEEDAPP
        name = release_stem(search_input)
        if context is not None:
            name = (
                self.resolve_tracker_title(
                    tracker,
                    self.generate_tracker_title(tracker, context, release_info),
                    context.media_input.require_input_path(),
                )
                or name
            )
        client = self._speedapp_client()
        return tracker, True, await asyncio.to_thread(client.check, name)

    def _speedapp_client(self) -> SpeedApp:
        return SpeedApp(
            self.config.settings.trackers.speedapp.api_token,
            self.config.settings.general.timeout,
        )

    async def _dupe_anthelion(
        self,
        media_input_payload: MediaInputPayload,
        media_search_payload: MediaSearchPayload,
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        first_file = media_input_payload.get_first_file(True)
        media_info = (
            media_input_payload.get_mediainfo(first_file) if first_file else None
        )
        results = await asyncio.to_thread(
            self._anthelion_client().search, media_search_payload, media_info
        )
        return TrackerSelection.ANTHELION, True, results

    def _anthelion_client(self) -> Anthelion:
        return Anthelion(
            self.config.settings.trackers.anthelion.api_key,
            self.config.settings.general.timeout,
            self.confirm_trump,
        )

    def _upload_client(self, tracker: TrackerSelection) -> SpeedApp | Anthelion | None:
        """What has to outlive one attempt at an upload, for a tracker that has
        such a thing: it remembers that the tracker has the release already."""
        if tracker is TrackerSelection.SPEEDAPP:
            return self._speedapp_client()
        if tracker is TrackerSelection.ANTHELION:
            return self._anthelion_client()
        return None

    async def _dupe_fearnopeer(
        self, tracker_sel: TrackerSelection, file_input: Path
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        return await self._aither_dupe_check(
            tracker_sel,
            file_input,
            FearNoPeerSearch,
            {"api_key": self.config.settings.trackers.fearnopeer.api_key},
        )

    async def _dupe_hdb(
        self,
        tracker_sel: TrackerSelection,
        file_input: Path,
        media_input_payload: MediaInputPayload,
        media_search_payload: MediaSearchPayload,
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        username = self.config.settings.trackers.hdb.username
        passkey = self.config.settings.trackers.hdb.passkey
        if not username or not passkey:
            return (
                tracker_sel,
                False,
                "HDB username or passkey missing",
            )
        try:
            first_file = media_input_payload.require_first_file()
            mediainfo_obj = media_input_payload.require_mediainfo(first_file)
            media_type = media_input_payload.require_media_type()
            hdb_search = HDBSearch(
                username=username,
                passkey=passkey,
                timeout=self.config.settings.general.timeout,
            ).search(
                input_path=file_input,
                media_type=media_type,
                mediainfo_obj=mediainfo_obj,
                imdb_id=media_search_payload.imdb_id,
                tvdb_id=media_search_payload.tvdb_id,
                genre_names=media_search_payload.genre_names,
                disc=disc_release(media_input_payload.discs[0], mediainfo_obj)
                if media_input_payload.discs
                else None,
            )
            if hdb_search:
                return tracker_sel, True, hdb_search
            else:
                return tracker_sel, True, []
        except Exception as e:
            return tracker_sel, False, str(e)

    async def _aither_dupe_check(
        self,
        tracker_sel: TrackerSelection,
        file_input: Path,
        search_cls: type[Unit3dBaseSearch],
        kwargs: dict[str, Any],
    ) -> tuple[TrackerSelection, bool, list[TrackerSearchResult] | str]:
        """Used solely for UNIT3D trackers."""
        try:
            # check to ensure we have data
            for k, v in kwargs.items():
                if not v:
                    return tracker_sel, False, f"{tracker_sel} key '{k}' is missing"
            # execute the search
            search = search_cls(**kwargs).search(file_name=file_input.name)
            if search:
                return tracker_sel, True, search
            else:
                return tracker_sel, True, []
        except Exception as e:
            return tracker_sel, False, str(e)

    @staticmethod
    def _upload_error_phase(error: Exception) -> UploadFailurePhase:
        phase = getattr(error, "phase", None)
        if phase == "health_check":
            return UploadFailurePhase.HEALTH_CHECK
        if phase == "download":
            return UploadFailurePhase.DOWNLOAD
        if phase == "injection":
            return UploadFailurePhase.INJECTION
        return UploadFailurePhase.UPLOAD

    @staticmethod
    def _is_automatic_upload_retryable(error: BaseException) -> bool:
        """Return whether retrying the upload request is safe enough to automate.

        Trackers annotate their own failures; an un-annotated error is treated
        as unsafe rather than guessed at from its message text.
        """
        if getattr(error, "server_accepted", False):
            # The POST may already have succeeded. Retrying the whole upload can
            # create a duplicate; only an explicit user decision may continue.
            return False

        retryable = getattr(error, "retryable", None)
        if retryable is not None:
            return bool(retryable)

        status_code = getattr(error, "status_code", None)
        if isinstance(status_code, int):
            # 408/429 mean the request was rejected before it could be
            # processed. A 5xx means the tracker received and answered the
            # request -- it may have recorded the upload before failing, so
            # it must not be retried automatically.
            return status_code == 408 or status_code == 429

        return False

    def _upload_tracker_with_retry(
        self,
        *,
        tracker: TrackerSelection,
        torrent_path: Path,
        tracker_health_cache: dict[TrackerSelection, bool],
        upload_request: Callable[[], Path | bool | str | None],
        queued_status_update: Callable[[str, str], None],
        queued_text_update: Callable[[str], None],
        caught_error: ErrorSignal,
        upload_retry_cb: Callable[[UploadFailure], UploadRetryAction] | None,
        record_outcome: Callable[[TrackerRunOutcome], None] | None = None,
    ) -> tuple[Path | bool | str | None, bool]:
        """Run one tracker upload with bounded automatic and user retries.

        `record_outcome` reports whether this tracker may be uploaded again.
        It is called on every exit path, including the cancel path -- a
        cancelled tracker whose upload provably never landed (an unreachable
        tracker, say) is the main thing worth deferring into a new job, so it
        must not be lumped in with "state unknown".
        """

        def report(outcome: TrackerRunOutcome) -> None:
            if record_outcome:
                record_outcome(outcome)

        total_attempts = 0
        manual_retries = 0
        # Once any attempt may have reached the tracker, a later one that
        # provably did not cannot make the release safe to upload again.
        may_have_landed = False

        while True:

            def upload_once() -> Path | bool | str:
                nonlocal total_attempts
                total_attempts += 1
                if total_attempts > 1:
                    # A previous health result may have become stale while the
                    # user waited or the automatic backoff elapsed.
                    tracker_health_cache.pop(tracker, None)
                ensure_tracker_health(
                    tracker=tracker,
                    timeout=self.config.settings.general.timeout,
                    cache=tracker_health_cache,
                    # `_upload_tracker_with_retry` already retries this call, so
                    # a nested budget here would multiply the wait before the
                    # user can intervene.
                    attempts=1,
                )
                result = upload_request()
                if not result:
                    raise TrackerError(
                        f"{tracker} did not report a successful upload",
                        retryable=False,
                    )
                return result

            def before_sleep(retry_state: object) -> None:
                # Retrying's concrete state exposes the attempt number, but the
                # callback is intentionally kept duck-typed for static checks.
                # It reports the attempt that just failed, so the attempt about
                # to start is one higher.
                failed_attempt = getattr(retry_state, "attempt_number", total_attempts)
                next_attempt = failed_attempt + 1
                tracker_health_cache.pop(tracker, None)
                queued_status_update(
                    str(tracker),
                    f"↻ Retrying upload ({next_attempt}/{RETRY_ATTEMPTS})",
                )
                queued_text_update(
                    f"<br /><span>Temporary upload failure for <b>{tracker}</b>; "
                    f"retrying ({next_attempt}/{RETRY_ATTEMPTS})</span>"
                )

            try:
                retrying = Retrying(
                    retry=retry_if_exception(self._is_automatic_upload_retryable),
                    stop=stop_after_attempt(RETRY_ATTEMPTS),
                    wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
                    before_sleep=before_sleep,
                    sleep=cancellation.sleep,
                    reraise=True,
                )
                result = (
                    retrying(lambda: cancellation.run_upload(upload_once)),
                    False,
                )
                report(TrackerRunOutcome.UPLOADED)
                return result
            except ProcessCancelled as stop:
                landed = may_have_landed or getattr(stop, "may_have_landed", False)
                report(
                    TrackerRunOutcome.MAY_HAVE_UPLOADED
                    if landed
                    else TrackerRunOutcome.NOT_ATTEMPTED
                )
                if landed:
                    queued_text_update(
                        f"<br /><span>{tracker} was sent the release and had not "
                        "answered yet: check there whether it has it</span>"
                    )
                raise
            except Exception as error:
                retryable = self._is_automatic_upload_retryable(error)
                safe_message = scrub_secrets(str(error))
                may_have_landed = may_have_landed or bool(
                    getattr(error, "server_accepted", False)
                )
                failure = UploadFailure(
                    tracker=tracker,
                    phase=self._upload_error_phase(error),
                    message=safe_message,
                    attempt=total_attempts,
                    automatic_attempts=RETRY_ATTEMPTS,
                    retryable=retryable,
                    server_accepted=may_have_landed,
                    torrent_path=torrent_path,
                )
                queued_status_update(str(tracker), "⚠️ Failed - awaiting action")
                queued_text_update(
                    f'<br /><span style="font-weight: bold; color: red;">'
                    f"Upload failed for {tracker}: {safe_message}</span>"
                )
                caught_error.emit(
                    f"Upload Error: {scrub_secrets(traceback.format_exc())}"
                )

                # An upload that may have reached the tracker can never be
                # retried automatically later; only a provable pre-send
                # failure is safe to carry into a deferred job.
                failed_outcome = (
                    TrackerRunOutcome.MAY_HAVE_UPLOADED
                    if failure.server_accepted
                    else TrackerRunOutcome.UPLOAD_FAILED
                )

                if upload_retry_cb is None:
                    report(failed_outcome)
                    return None, False

                action = upload_retry_cb(failure)
                if action is UploadRetryAction.RETRY:
                    manual_retries += 1
                    queued_status_update(
                        str(tracker),
                        f"↻ Retrying upload (manual attempt {manual_retries})",
                    )
                    continue
                if action is UploadRetryAction.CANCEL:
                    queued_status_update(str(tracker), "⏹ Cancelled")
                    report(failed_outcome)
                    raise ProcessCancelled from error
                if failure.phase is UploadFailurePhase.DOWNLOAD:
                    # The upload POST already succeeded; only fetching the
                    # tracker's copy of the torrent failed, and the user
                    # chose to keep the release as-is. Report this
                    # distinctly from a genuine skip so nobody reads this as
                    # "never uploaded" and re-uploads by hand.
                    queued_status_update(
                        str(tracker), "⚠️ Uploaded - tracker torrent not downloaded"
                    )
                    queued_text_update(
                        f"<br /><span>Upload succeeded for <b>{tracker}</b>; kept "
                        "after the tracker's torrent copy could not be "
                        "downloaded</span>"
                    )
                    report(TrackerRunOutcome.UPLOADED)
                else:
                    queued_status_update(str(tracker), "⏭ Skipped")
                    queued_text_update(
                        "<br /><span>Skipped upload after user decision</span>"
                    )
                    report(
                        TrackerRunOutcome.SKIPPED
                        if failed_outcome is TrackerRunOutcome.UPLOAD_FAILED
                        else failed_outcome
                    )
                return None, True

    def _inject_with_user_retry(
        self,
        *,
        tracker: TrackerSelection,
        tracker_name: str,
        torrent_path: Path,
        file_input: Path,
        queued_text_update: Callable[[str], None],
        queued_status_update: Callable[[str, str], None],
        caught_error: ErrorSignal,
        upload_retry_cb: Callable[[UploadFailure], UploadRetryAction] | None,
        qbittorrent_save_path: str | None = None,
    ) -> tuple[bool, str | None]:
        """Inject a torrent, letting the user retry on failure.

        The torrent is already on the tracker at this point, so retrying an
        injection cannot create a duplicate upload.
        """
        attempt = 0
        while True:
            attempt += 1
            try:
                self._handle_injection(
                    queued_text_update=queued_text_update,
                    tracker_name=tracker_name,
                    torrent_path=torrent_path,
                    file_input=file_input,
                    qbittorrent_save_path=qbittorrent_save_path,
                )
                return True, None
            except Exception as error:
                caught_error.emit(
                    f"Injection Error: {scrub_secrets(traceback.format_exc())}"
                )
                # rTorrent embeds credentials as userinfo in its host URI, and
                # `RTorrentClient.inject_torrent` has no exception handling of
                # its own, so an `xmlrpc.client.ProtocolError` carrying the
                # full netloc can reach here; scrub once and reuse everywhere
                # below instead of interpolating the raw error.
                safe_message = scrub_secrets(str(error))
                if upload_retry_cb is None:
                    queued_status_update(
                        tracker_name, f"❌ Failed to inject torrent ({safe_message})"
                    )
                    return False, safe_message

                failure = UploadFailure(
                    tracker=tracker,
                    phase=UploadFailurePhase.INJECTION,
                    message=safe_message,
                    attempt=attempt,
                    automatic_attempts=0,
                    retryable=True,
                    server_accepted=False,
                    torrent_path=torrent_path,
                )
                queued_status_update(
                    tracker_name, "⚠️ Injection failed - awaiting action"
                )
                action = upload_retry_cb(failure)
                if action is UploadRetryAction.RETRY:
                    queued_status_update(
                        tracker_name, f"↻ Retrying injection (attempt {attempt + 1})"
                    )
                    continue
                if action is UploadRetryAction.CANCEL:
                    queued_status_update(tracker_name, "⏹ Cancelled")
                    raise ProcessCancelled from error
                queued_status_update(
                    tracker_name, f"❌ Failed to inject torrent ({safe_message})"
                )
                return False, safe_message

    def stand_in_images(
        self, context: ProcessingContext, trackers: Iterable[TrackerSelection]
    ) -> dict[TrackerSelection, dict[int, ImageUploadData]]:
        """Each tracker's images as `handle_images_for_trackers` will return
        them, with stand-in links for those not uploaded yet. Sends nothing."""
        shared = context.shared_data
        count = _expected_image_count(context)
        images: dict[TrackerSelection, dict[int, ImageUploadData]] = {}
        for tracker in trackers:
            selection = shared.tracker_image_hosts.get(tracker)
            if selection is None:
                continue
            destination = selection.img_to
            if destination is ImageSource.URLS:
                own = dict(enumerate(shared.url_data))
            elif isinstance(destination, ImageHostRef) and destination != DISABLED_HOST:
                have = self._reusable_uploaded_images(context, tracker, destination)
                missing = {
                    position: stand_in_image(position) for position in range(count or 0)
                }
                own = dict(sorted((missing | (have or {})).items()))
            else:
                continue
            if own:
                images[tracker] = own
        return images

    def graphs_wanted(
        self,
        context: ProcessingContext,
        trackers: Iterable[TrackerSelection],
        template_text: str | None = None,
    ) -> tuple[dict[TrackerSelection, set[Graph]], list[TrackerSelection]]:
        """The graphs each tracker's template has a token for, and those whose
        images go to no host, so that they cannot have any."""
        wanted: dict[TrackerSelection, set[Graph]] = {}
        homeless: list[TrackerSelection] = []
        for tracker in trackers:
            text = template_text
            if text is None and (name := self._nfo_template(tracker)):
                text = self.template_selector_be.read_template(name=name)
            if not (graphs := graphs_in(text)):
                continue
            if self._graph_host(context, tracker) is None:
                homeless.append(tracker)
            else:
                wanted[tracker] = graphs
        return wanted, homeless

    @staticmethod
    def _graph_host(
        context: ProcessingContext, tracker: TrackerSelection
    ) -> ImageHostRef | None:
        selection = context.shared_data.tracker_image_hosts.get(tracker)
        host = selection.img_to if selection else None
        return (
            host if isinstance(host, ImageHostRef) and host != DISABLED_HOST else None
        )

    def make_graphs(
        self,
        context: ProcessingContext,
        wanted: Collection[Graph],
        progress: Callable[[str, float], None],
    ) -> tuple[dict[Graph, Path], list[str]]:
        """The pictures of the release, and what stood in the way of any."""
        media = context.media_input.primary_media_file()
        if not wanted or media is None:
            return {}, []
        if not media.is_file():
            return {}, ["No graphs can be made: the release's file is not there"]
        made, problems = make_graphs(
            wanted,
            media,
            context.media_input.get_mediainfo(media),
            context.media_input.require_working_dir() / GRAPHS_DIR_NAME,
            self.config.settings.dependencies,
            progress,
        )
        return made, [
            f"{graph.label} left out: {why}" for graph, why in problems.items()
        ]

    def stand_in_graphs(
        self,
        context: ProcessingContext,
        wanted: Mapping[TrackerSelection, set[Graph]],
        made: Collection[Graph],
    ) -> dict[TrackerSelection, dict[Graph, ImageUploadData]]:
        """Each tracker's graphs, with stand-in links for those not uploaded
        yet. Sends nothing."""
        links: dict[TrackerSelection, dict[Graph, ImageUploadData]] = {}
        for tracker, graphs in wanted.items():
            host = self._graph_host(context, tracker)
            have = context.shared_data.uploaded_graphs.get(host, {}) if host else {}
            links[tracker] = {
                graph: have.get(graph) or stand_in_graph(graph)
                for graph in sorted(graphs)
                if graph in made or graph in have
            }
        return links

    def handle_graphs(
        self,
        context: ProcessingContext,
        trackers: Iterable[TrackerSelection],
        nfo_edits: Mapping[TrackerSelection, str],
        queued_text_update: Callable[[str], None],
        progress_bar_cb: Callable[[float], None],
        image_retry_cb: Callable[[ImageUploadFailure], ImageRetryDecision]
        | None = None,
    ) -> dict[TrackerSelection, dict[Graph, ImageUploadData]]:
        """Upload the graphs the trackers' NFOs have, each once to a host.

        Kept apart from the screenshots, which are counted and filed by their
        position. One that cannot be made is left out; one that cannot be
        uploaded stops the run, as a screenshot does.
        """
        trackers = list(trackers)
        wanted, _homeless = self.graphs_wanted(
            context, [tracker for tracker in trackers if tracker not in nfo_edits]
        )
        for tracker in trackers:
            # one that was edited has the links it is to have
            linked = stand_ins_in(nfo_edits.get(tracker, ""))
            if graphs := {graph for graph in Graph if graph in linked}:
                wanted[tracker] = graphs
        if not wanted:
            return {}
        uploaded = context.shared_data.uploaded_graphs
        hosts: dict[ImageHostRef, dict[TrackerSelection, set[Graph]]] = {}
        for tracker, graphs in wanted.items():
            if host := self._graph_host(context, tracker):
                hosts.setdefault(host, {})[tracker] = graphs
        missing = {
            graph
            for host, waiting in hosts.items()
            for graph in set().union(*waiting.values()) - set(uploaded.get(host, {}))
        }
        made, problems = self.make_graphs(
            context, missing, lambda _message, percent: progress_bar_cb(percent)
        )
        for problem in problems:
            LOG.warning(LOG.LOG_SOURCE.BE, problem)
            queued_text_update(f"<br /><span>{escape(problem)}</span>")

        links: dict[TrackerSelection, dict[Graph, ImageUploadData]] = {}
        for host, waiting in hosts.items():
            asked = set().union(*waiting.values())
            order = [
                g for g in sorted(asked) if g in made or g in uploaded.get(host, {})
            ]
            carried = {
                host: {
                    index: uploaded[host][graph]
                    for index, graph in enumerate(order)
                    if graph in uploaded.get(host, {})
                }
            }
            sent_to: dict[TrackerSelection, ImageHostRef | ImageSource] = dict.fromkeys(
                waiting, host
            )
            try:
                self._upload_images_for_hosts(
                    context=context,
                    hosts={host},
                    # a position that is carried is never read
                    files=[made.get(graph, Path()) for graph in order],
                    carried=carried,
                    tracker_to_host_map=sent_to,
                    queued_text_update=queued_text_update,
                    progress_bar_cb=progress_bar_cb,
                    image_retry_cb=image_retry_cb,
                    record={},
                )
            finally:
                for where, images in carried.items():
                    if images:
                        uploaded.setdefault(where, {}).update(
                            {order[index]: data for index, data in images.items()}
                        )
            for tracker, graphs in waiting.items():
                where = sent_to[tracker]
                have = (
                    uploaded.get(where, {}) if isinstance(where, ImageHostRef) else {}
                )
                links[tracker] = {
                    g: have[g] for g in order if g in graphs and g in have
                }
                if lost := [g.label for g in order if g in graphs and g not in have]:
                    raise ImageHostError(
                        f"{', '.join(lost)} for {tracker} could not be uploaded to {where}"
                    )
        return links

    def render_release_data(
        self,
        context: ProcessingContext,
        trackers: Iterable[TrackerSelection],
        images: Mapping[TrackerSelection, dict[int, ImageUploadData]],
        prompt_answers: Mapping[str, str],
        graphs: Mapping[TrackerSelection, Mapping[Graph, ImageUploadData]]
        | None = None,
        template_text: str | None = None,
    ) -> dict[TrackerSelection, dict[str, str | None]]:
        """Each tracker's title and NFO, with its `images` and `graphs` in the NFO.

        `template_text` is used in place of the trackers' own templates, to see
        what one that is being edited makes of the release.

        Changes nothing and sends nothing, so it can be run for a review and
        again for the upload. A tracker whose NFO is already on the context (a
        prepared job) keeps it.
        """
        release_info = build_series_release_info(context.media_input)
        rendered: dict[TrackerSelection, dict[str, str | None]] = {}
        for cur_tracker in trackers:
            tracker_info = self.config.settings.trackers.by_selection()[cur_tracker]

            # Generate the tracker title first. It arrives already
            # normalised -- the entry's separator, colon and vocabulary are
            # part of rendering it now, rather than a second pass applied
            # here and again in the uploader.
            tracker_title = self.resolve_tracker_title(
                cur_tracker,
                self.generate_tracker_title(
                    tracker=cur_tracker,
                    context=context,
                    release_info=release_info,
                ),
                context.media_input.require_input_path(),
            )

            # Everything below renders an NFO, which a prepared tracker
            # already has. Its stored body is kept verbatim and only the
            # freshly built title replaces what was saved.
            reused = context.shared_data.tracker_release_data.get(cur_tracker)
            if reused is not None and template_text is None:
                rendered[cur_tracker] = {**reused, "title": tracker_title}
                continue

            template_name = self._nfo_template(cur_tracker)
            nfo_template = template_text
            if nfo_template is None and template_name:
                nfo_template = self.template_selector_be.read_template(
                    name=template_name
                )
            user_tokens = dict(prompt_answers) | {
                k: v for k, (v, _) in self.config.settings.user_tokens.tokens.items()
            }
            nfo = ""
            tracker_images = None
            format_images_to_str: str | None = None
            formatted_screens = None
            comparison_screens = None
            even_screens = None
            even_screens_str = None
            odd_screens = None
            odd_screens_str = None
            if cur_tracker in images:
                tracker_images = images[cur_tracker]
                format_images_to_str = format_image_data_to_str(
                    cur_tracker,
                    tracker_images,
                    tracker_info.url_type,
                    tracker_info.column_s,
                    tracker_info.column_space,
                    tracker_info.row_space,
                )
                formatted_screens = format_image_tag(
                    cur_tracker,
                    format_images_to_str,
                    getattr(tracker_info, "image_width", 350),
                )
                if context.shared_data.is_comparison_images:
                    comparison_screens = format_image_data_to_comparison(tracker_images)
                    even_screens = get_parity_images(data=tracker_images)
                    odd_screens = get_parity_images(data=tracker_images, even=False)
                    even_screens_str = get_parity_images_to_str(data=tracker_images)
                    odd_screens_str = get_parity_images_to_str(
                        data=tracker_images, even=False
                    )
            formatted_graphs = {
                str(graph): format_image_tag(
                    cur_tracker,
                    format_image_data_to_str(
                        cur_tracker, {0: link}, tracker_info.url_type, 1, 0, 0
                    ),
                    getattr(tracker_info, "image_width", 350),
                )
                for graph, link in (graphs or {}).get(cur_tracker, {}).items()
            }
            if nfo_template:
                nfo_output = TokenReplacer(
                    media_input_obj=context.media_input,
                    jinja_engine=context.jinja_engine,
                    token_string=nfo_template,
                    media_search_obj=context.media_search,
                    unfilled_token_mode=UnfilledTokenRemoval.KEEP,
                    releasers_name=self.config.settings.general.releasers_name,
                    group_tag=self.config.settings.general.release_group,
                    screen_shots=formatted_screens,
                    screen_shots_comparison=comparison_screens,
                    screen_shots_even_obj=even_screens,
                    screen_shots_odd_obj=odd_screens,
                    screen_shots_even_str=even_screens_str,
                    screen_shots_odd_str=odd_screens_str,
                    graphs=formatted_graphs,
                    release_notes=context.shared_data.release_notes,
                    encode_logs=context.shared_data.encode_logs,
                    edition_override=context.shared_data.dynamic_data.get(
                        "edition_override"
                    ),
                    frame_size_override=context.shared_data.dynamic_data.get(
                        "frame_size_override"
                    ),
                    override_tokens=context.shared_data.dynamic_data.get(
                        "override_tokens"
                    ),
                    user_tokens=user_tokens,
                    title_clean_rules=self.config.settings.global_management.title_clean_rules,
                    video_dynamic_range=self.config.settings.global_management.video_dynamic_range,
                    **self._release_info_token_kwargs(
                        release_info,
                        self.config.settings.series.multi_episode_style,
                    ),
                ).get_output()
                if not isinstance(nfo_output, str):
                    raise ValueError("NFO should be a string")
                nfo = nfo_output

            # run token replacer plugin if available
            if self.config.settings.general.enable_plugins:
                token_replacer_plugin = self.config.settings.plugins.token_replacer
                if token_replacer_plugin:
                    record = self.config.plugin_manager.get(token_replacer_plugin)
                    if record and record.definition.token_replacer is not None:
                        LOG.info(
                            LOG.LOG_SOURCE.BE,
                            f"Running token replacer plugin for tracker: {cur_tracker}",
                        )
                        nfo = self.config.plugin_manager.replace_tokens(
                            token_replacer_plugin,
                            TokenReplaceRequest(
                                config=self.config,
                                context=context,
                                text=nfo,
                                trackers=(cur_tracker,),
                                tracker_images=(
                                    tracker_images if cur_tracker in images else None
                                ),
                                formatted_screens=formatted_screens,
                                preview=False,
                                source_available=_media_source_available(
                                    context.media_input
                                ),
                            ),
                        )

            rendered[cur_tracker] = {"title": tracker_title, "nfo": nfo}
        return rendered

    def process_trackers(
        self,
        process_dict: dict[str, Any],
        queued_status_update: Callable[[str, str], None],
        queued_text_update: Callable[[str], None],
        queued_text_update_replace_last_line: Callable[[str], None],
        progress_bar_cb: Callable[[float], None],
        caught_error: ErrorSignal,
        context: ProcessingContext,
        token_prompt_cb: Callable[[Sequence[str] | None], dict[str, str] | None]
        | None = None,
        upload_retry_cb: Callable[[UploadFailure], UploadRetryAction] | None = None,
        image_retry_cb: Callable[[ImageUploadFailure], ImageRetryDecision]
        | None = None,
        run_outcome_cb: Callable[[TrackerSelection, TrackerRunOutcome], None]
        | None = None,
        phase: RunPhase = RunPhase.FULL,
        nfo_edits: Mapping[TrackerSelection, str] | None = None,
        stop_requested: Callable[[], bool] | None = None,
    ) -> None:
        """Upload to every tracker in `process_dict`.

        `nfo_edits` are NFOs changed in a review held before this was called;
        stand-in screenshot links in them become the uploaded ones.
        `stop_requested` is asked before each tracker: once it says so, the
        rest are left alone and ProcessCancelled is raised. One that is being
        uploaded to is finished first. A run that is cancelled
        (`cancellation`) does not wait for that.
        """
        if getattr(context.media_input, "rename_plan", None) is not None:
            raise ProcessError(
                "This release's files are still to be renamed. Resume its job "
                "where it was started: from the web UI or with nfoforge jobs."
            )

        # make sure we have all the latest templates in case one was changed meanwhile
        self.template_selector_be.load_templates()
        self._qbit_torrents = {}

        # Before anything reads the overrides -- the qBittorrent save path
        # below is the first to.
        self._seed_claim_overrides(context)

        def record_outcome(
            tracker: TrackerSelection, outcome: TrackerRunOutcome
        ) -> None:
            """Report a tracker's fate structurally, not just as status text.

            The per-tracker status this method already emits is display-only
            and never read back, so it cannot answer "may this be uploaded
            again?" -- which is what deciding whether a tracker can be carried
            into a deferred job depends on.
            """
            if run_outcome_cb:
                run_outcome_cb(tracker, outcome)

        qbittorrent_save_path = None
        if (
            self.config.settings.torrent_clients.qbittorrent.enabled
            and not self.skip_injection
        ):
            qbittorrent_save_path = resolve_qbittorrent_save_path(
                self.config.settings,
                context,
            )

        # handle image uploading
        images = self.handle_images_for_trackers(
            context, process_dict, queued_text_update, progress_bar_cb, image_retry_cb
        )
        graphs = self.handle_graphs(
            context,
            [
                tracker
                for name in process_dict
                # one that is prepared has its NFO, links and all
                if (tracker := TrackerSelection(name))
                not in context.shared_data.tracker_release_data
                or tracker in (nfo_edits or {})
            ],
            nfo_edits or {},
            queued_text_update,
            progress_bar_cb,
            image_retry_cb,
        )

        cancellation.raise_if_cancelled()

        self.progress_bar_cb = progress_bar_cb
        # A resumed job can carry a torrent it already hashed; the caller has
        # verified the media is unchanged before offering it, so cloning from
        # it is safe and skips the run's most expensive step entirely.
        base_torrent_file: Path | None = None
        carried_torrent = context.shared_data.base_torrent
        if carried_torrent and carried_torrent.is_file():
            base_torrent_file = carried_torrent
            queued_text_update(
                "<br /><span>Reusing the torrent saved with this job "
                "(no re-hash needed)</span>"
            )
        tracker_health_cache: dict[TrackerSelection, bool] = {}

        # get media input - use context instead of config
        media_input = context.media_input.require_input_path()
        input_kind = getattr(context.media_input, "input_is_directory", None)
        input_is_directory = (
            bool(input_kind()) if callable(input_kind) else media_input.is_dir()
        )
        release_info = build_series_release_info(context.media_input)

        # process
        queued_text_update(
            '<br /><h3 style="margin-bottom: 0; padding-bottom: 0;">🌐 Trackers:</h3>'
        )

        # A prepared job carries a finished NFO, so no NFO is rendered for it
        # and neither prompt fires -- that silence is what lets such a job be
        # uploaded unattended, by a queue or otherwise. Its title is a separate
        # matter: titles come from the tracker's hardcoded rules and are always
        # rebuilt, so a rules fix shipped in a release reaches a job that was
        # prepared before it. Rebuilding one cannot prompt (see
        # `generate_tracker_title`), so the unattended property is untouched.
        prepared_trackers = set(context.shared_data.tracker_release_data)
        reused_nfo_trackers = tuple(
            name for name in process_dict if TrackerSelection(name) in prepared_trackers
        )
        trackers_to_generate = tuple(
            name
            for name in process_dict
            if TrackerSelection(name) not in prepared_trackers
        )
        already_prepared = not trackers_to_generate
        if reused_nfo_trackers:
            # a mixed job used to say nothing at all, since the old message was
            # only printed when every tracker was prepared
            scope = (
                ""
                if already_prepared
                else ' for <span style="font-weight: bold;">'
                f"{', '.join(reused_nfo_trackers)}</span>"
            )
            queued_text_update(
                f"<br /><span>Reusing the NFOs saved with this job{scope}; titles "
                "are rebuilt from the current tracker rules</span>"
            )

        # base user tokens, this will be filled with prompt tokens as well if needed
        base_usr_tokens: dict[str, str] = dict(context.shared_data.prompt_token_answers)

        # find all prompt tokens
        if token_prompt_cb and not already_prepared:
            unresolved_tokens = self.unresolved_prompt_tokens(
                trackers_to_generate, base_usr_tokens
            )
            if unresolved_tokens:
                # use a callback to wait for a response from the frontend
                response = token_prompt_cb(unresolved_tokens)
                if response:
                    base_usr_tokens.update(response)

        # generate tracker titles first, then NFOs
        tracker_release_data: dict[TrackerSelection, dict[str, str | None]] = dict(
            context.shared_data.tracker_release_data
        )
        if not already_prepared:
            queued_text_update("<br /><span>Generating tracker titles and NFOs</span>")
        tracker_release_data.update(
            self.render_release_data(
                context,
                [TrackerSelection(name) for name in process_dict],
                images,
                base_usr_tokens,
                graphs,
            )
        )
        for tracker, edited in (nfo_edits or {}).items():
            if tracker not in tracker_release_data:
                continue
            try:
                nfo = fill_stand_ins(
                    edited, images.get(tracker, {}), graphs.get(tracker)
                )
            except ValueError as error:
                raise ProcessError(
                    f"The edited NFO for {tracker} cannot be used: {error}. "
                    "Nothing was uploaded to a tracker."
                ) from error
            tracker_release_data[tracker] = {
                **tracker_release_data[tracker],
                "nfo": nfo,
            }

        # Record the finished titles/NFOs and the prompt answers onto the
        # context, so saving after this point produces a prepared job rather
        # than one that would regenerate and re-ask.
        context.shared_data.tracker_release_data.clear()
        context.shared_data.tracker_release_data.update(tracker_release_data)
        context.shared_data.prompt_token_answers.clear()
        context.shared_data.prompt_token_answers.update(base_usr_tokens)
        if not already_prepared:
            self._record_template_fingerprints(process_dict, context)

        def stop_before(remaining: Sequence[str]) -> None:
            if stop_requested is None or not stop_requested():
                return
            for name in remaining:
                queued_status_update(name, "⏹ Cancelled")
                record_outcome(TrackerSelection(name), TrackerRunOutcome.NOT_ATTEMPTED)
            self.disconnect_from_clients()
            raise ProcessCancelled("Stopped when asked")

        cancellation.raise_if_cancelled()
        stop_before(list(process_dict))

        # Hash once, here, before any tracker is touched, and only when there is
        # at least one tracker to stamp for.
        if process_dict:
            base_torrent_file = self._prepare_base_torrent(
                working_dir=context.media_input.require_working_dir(),
                media_input=media_input,
                carried_torrent=base_torrent_file,
                queued_text_update=queued_text_update,
                input_is_directory=input_is_directory,
            )

        # loop from the start and process jobs
        for idx, (tracker_name, path_data) in enumerate(process_dict.items()):
            stop_before(list(process_dict)[idx:])
            queued_status_update(tracker_name, "▶️ Processing")
            queued_text_update(
                f'<br /><span>Starting work for <span style="font-weight: bold;">{tracker_name}</span></span>'
            )

            # get tracker object and tracker info
            cur_tracker = TrackerSelection(tracker_name)
            tracker_info = self.config.settings.trackers.by_selection()[cur_tracker]

            # get tracker title and nfo data
            cur_tracker_release_data = tracker_release_data.get(cur_tracker, {})
            cur_tracker_title = cur_tracker_release_data.get("title") or ""

            # get just the torrent path (there is other data that we currently aren't using)
            # >>> {'path': WindowsPath('path.torrent'), 'image_host': 'URLs',
            # 'image_host_data': ImageUploadFromTo(img_from=<ImageSource.URLS: 'URLs'>, img_to=<ImageSource.URLS: 'URLs'>)}
            torrent_path: Path = path_data["path"]

            # output current tracker title we're using
            if cur_tracker_title:
                queued_text_update(f"<br />Release title: {cur_tracker_title}")

            # Torrent file: every tracker gets a stamped clone of the neutral
            # base, the first one included. No tracker's artifact is ever
            # another tracker's clone source, so a UNIT3D upload replacing this
            # file with the server's rewritten copy (see
            # Unit3dBaseUploader._download_uploaded_torrent) cannot leak that
            # tracker's announce, source, comment or "created by" into anyone
            # else's torrent.
            queued_text_update("<br /><span>Cloning torrent</span>")
            if not base_torrent_file:
                raise FileNotFoundError(
                    "Failed to determine base torrent file to clone"
                )
            clone = clone_torrent(
                tracker_info=tracker_info,
                torrent_path=torrent_path,
                base_torrent_file=base_torrent_file,
                tracker_name=tracker_name,
            )
            _ = write_torrent(torrent_instance=clone, torrent_path=torrent_path)

            nfo = cur_tracker_release_data.get("nfo") or ""
            if nfo:
                with open(
                    torrent_path.with_suffix(".nfo"), "w", encoding="utf-8"
                ) as log_out:
                    log_out.write(nfo)

            if phase is RunPhase.PREPARE:
                # everything this tracker needs now exists; publishing is what a
                # later run (or the queue) does with it
                queued_status_update(tracker_name, "📦 Prepared")
                queued_text_update(
                    "<br /><span>Prepared torrent and NFO; not uploading</span>"
                )
                continue

            # pre upload plugin
            pre_upload_decision, pre_upload_error = self._run_pre_upload_plugin(
                cur_tracker=cur_tracker,
                context=context,
                torrent_path=torrent_path,
                queued_text_update=queued_text_update,
                queued_text_update_replace_last_line=(
                    queued_text_update_replace_last_line
                ),
            )
            if pre_upload_error:
                # One tracker's plugin failure must not cancel the rest of the
                # queue, so this continues rather than propagating.
                LOG.error(
                    LOG.LOG_SOURCE.BE,
                    f"Pre-upload plugin failed for {cur_tracker}: {pre_upload_error}",
                )
                queued_status_update(tracker_name, "❌ Failed")
                # failed before any upload request was built, so this tracker
                # is safe to carry into a deferred job
                record_outcome(cur_tracker, TrackerRunOutcome.UPLOAD_FAILED)
                continue

            # upload
            uploads = self.upload_overrides.get(
                cur_tracker, tracker_info.upload_enabled
            )
            if uploads and pre_upload_decision is not PreUploadDecision.SKIP:
                execute_upload = None
                skipped_upload = False
                try:
                    queued_text_update(
                        "<br /><span>Checking tracker availability and uploading "
                        "release</span>"
                    )
                    client = self._upload_client(cur_tracker)
                    client_options = {"client": client} if client else {}
                    execute_upload, skipped_upload = self._upload_tracker_with_retry(
                        tracker=cur_tracker,
                        torrent_path=torrent_path,
                        tracker_health_cache=tracker_health_cache,
                        upload_request=lambda cur_tracker=cur_tracker, torrent_path=torrent_path, nfo=nfo, cur_tracker_title=cur_tracker_title, context=context, release_info=release_info, client_options=client_options: (
                            self.upload(
                                tracker=cur_tracker,
                                torrent_file=torrent_path,
                                nfo=nfo,
                                tracker_title=cur_tracker_title,
                                context=context,
                                release_info=release_info,
                                **client_options,
                            )
                        ),
                        queued_status_update=queued_status_update,
                        queued_text_update=queued_text_update,
                        caught_error=caught_error,
                        upload_retry_cb=upload_retry_cb,
                        record_outcome=lambda outcome, tracker=cur_tracker: (
                            record_outcome(tracker, outcome)
                        ),
                    )

                    if execute_upload:
                        queued_text_update(
                            "<br /><span>Successfully uploaded release</span>"
                        )
                        if isinstance(client, Anthelion) and client.notice:
                            queued_text_update(
                                f"<br /><span>{escape(client.notice)}</span>"
                            )
                        # handle injection
                        injection_succeeded, injection_error = (
                            self._inject_with_user_retry(
                                tracker=cur_tracker,
                                tracker_name=tracker_name,
                                torrent_path=torrent_path,
                                file_input=media_input,
                                queued_text_update=queued_text_update,
                                queued_status_update=queued_status_update,
                                caught_error=caught_error,
                                upload_retry_cb=upload_retry_cb,
                                qbittorrent_save_path=qbittorrent_save_path,
                            )
                        )
                        if injection_succeeded:
                            queued_status_update(tracker_name, "✅ Complete")
                            self._run_post_upload_plugin(
                                cur_tracker=cur_tracker,
                                context=context,
                                torrent_path=torrent_path,
                                outcome=PostUploadOutcome.SUCCESS,
                                queued_text_update=queued_text_update,
                                queued_text_update_replace_last_line=(
                                    queued_text_update_replace_last_line
                                ),
                            )
                        else:
                            # the release is already on the tracker, so this
                            # must never be offered for a deferred re-upload
                            record_outcome(
                                cur_tracker, TrackerRunOutcome.INJECTION_FAILED
                            )
                            self._run_post_upload_plugin(
                                cur_tracker=cur_tracker,
                                context=context,
                                torrent_path=torrent_path,
                                outcome=PostUploadOutcome.INJECTION_FAILED,
                                queued_text_update=queued_text_update,
                                queued_text_update_replace_last_line=(
                                    queued_text_update_replace_last_line
                                ),
                                error=injection_error,
                            )
                    else:
                        # `_upload_tracker_with_retry` already reported the
                        # skip (with phase-appropriate status/text) when it
                        # returned; nothing further to say here. A mid-retry
                        # user skip is deliberately not a post-upload
                        # `SKIPPED` outcome -- that value is reserved for a
                        # pre_upload plugin's decision, below.
                        if not skipped_upload:
                            queued_text_update(
                                '<br /><span style="font-weight: bold; color: red;">Failed to upload release, '
                                "check logs for information</span>"
                            )
                            queued_status_update(tracker_name, "❌ Failed")
                            self._run_post_upload_plugin(
                                cur_tracker=cur_tracker,
                                context=context,
                                torrent_path=torrent_path,
                                outcome=PostUploadOutcome.UPLOAD_FAILED,
                                queued_text_update=queued_text_update,
                                queued_text_update_replace_last_line=(
                                    queued_text_update_replace_last_line
                                ),
                                error="Failed to upload release; check logs for information",
                            )
                except ProcessCancelled:
                    for remaining_tracker in list(process_dict)[idx:]:
                        queued_status_update(remaining_tracker, "⏹ Cancelled")
                    # the tracker at `idx` already reported its own outcome
                    # before raising; everything after it was never touched
                    for remaining_tracker in list(process_dict)[idx + 1 :]:
                        record_outcome(
                            TrackerSelection(remaining_tracker),
                            TrackerRunOutcome.NOT_ATTEMPTED,
                        )
                    self.disconnect_from_clients()
                    raise
                except Exception as upload_error:
                    queued_text_update(
                        '<br /><br /><p style="font-weight: bold; color: red;">Failed to upload '
                        f"release, check logs for information ({upload_error})</p>",
                    )
                    caught_error.emit(
                        f"Upload Error: {scrub_secrets(traceback.format_exc())}"
                    )
                    queued_status_update(tracker_name, "❌ Failed")
                    # an unexpected error anywhere in this block leaves the
                    # upload's fate genuinely unknown, so refuse to offer it
                    # for a deferred re-upload
                    record_outcome(cur_tracker, TrackerRunOutcome.MAY_HAVE_UPLOADED)
                    self._run_post_upload_plugin(
                        cur_tracker=cur_tracker,
                        context=context,
                        torrent_path=torrent_path,
                        outcome=PostUploadOutcome.UPLOAD_FAILED,
                        queued_text_update=queued_text_update,
                        queued_text_update_replace_last_line=(
                            queued_text_update_replace_last_line
                        ),
                        error=scrub_secrets(str(upload_error)),
                    )
            elif not uploads:
                queued_text_update(
                    "<br /><span>Skipping upload & injection, upload is disabled</span>"
                )
                queued_status_update(tracker_name, "✅ Complete")
                record_outcome(cur_tracker, TrackerRunOutcome.UPLOAD_DISABLED)
            else:
                queued_text_update(
                    "<br /><span>Skipping upload & injection, upload is disabled via plugin</span>"
                )
                queued_status_update(tracker_name, "✅ Complete")
                record_outcome(cur_tracker, TrackerRunOutcome.UPLOAD_DISABLED)
                self._run_post_upload_plugin(
                    cur_tracker=cur_tracker,
                    context=context,
                    torrent_path=torrent_path,
                    outcome=PostUploadOutcome.SKIPPED,
                    queued_text_update=queued_text_update,
                    queued_text_update_replace_last_line=(
                        queued_text_update_replace_last_line
                    ),
                )

            nfo_generated_str = "NFO & " if nfo else ""
            queued_text_update(
                f"<br /><span>Generated {nfo_generated_str}torrent output directory:\n{torrent_path.parent}</span><br />",
            )

        if not cancellation.cancelled():
            self._check_seeding(queued_text_update, queued_status_update)

        # disconnect from clients and reset related variables after use
        self.disconnect_from_clients()

    def _run_pre_upload_plugin(
        self,
        cur_tracker: TrackerSelection,
        context: ProcessingContext,
        torrent_path: Path,
        queued_text_update: Callable[[str], None],
        queued_text_update_replace_last_line: Callable[[str], None],
    ) -> tuple[PreUploadDecision | None, str | None]:
        """Run the configured pre-upload plugin for one tracker.

        Returns ``(decision, None)`` on success or when no plugin applies, and
        ``(None, message)`` when the plugin failed. Returning the failure
        rather than raising is what keeps one tracker's plugin from cancelling
        the rest of the queue, and it is what makes that property testable.
        """
        if not self.config.settings.general.enable_plugins:
            return None, None

        pre_upload_plugin = self.config.settings.plugins.pre_upload
        if not pre_upload_plugin:
            return None, None

        record = self.config.plugin_manager.get(pre_upload_plugin)
        if not record or record.definition.pre_upload is None:
            return None, None

        try:
            decision = self.config.plugin_manager.run_pre_upload(
                pre_upload_plugin,
                PreUploadRequest(
                    config=self.config,
                    context=context,
                    tracker=cur_tracker,
                    torrent_file=torrent_path,
                    reporter=UploadReporter(
                        append_text=queued_text_update,
                        replace_last_line=queued_text_update_replace_last_line,
                        set_progress=self.progress_bar_cb or (lambda _value: None),
                    ),
                    source_available=_media_source_available(context.media_input),
                ),
            )
        except PluginExecutionError as error:
            return None, str(error)
        return decision, None

    def _run_post_upload_plugin(
        self,
        cur_tracker: TrackerSelection,
        context: ProcessingContext,
        torrent_path: Path,
        outcome: PostUploadOutcome,
        queued_text_update: Callable[[str], None],
        queued_text_update_replace_last_line: Callable[[str], None],
        error: str | None = None,
    ) -> None:
        """Run the configured post-upload plugin for one tracker, if any.

        Never raises and never changes tracker status: the tracker's work is
        already finished by the time this runs, so a broken notifier plugin
        must not retroactively flip an already-reported outcome. Failures
        are logged only.
        """
        if not self.config.settings.general.enable_plugins:
            return

        post_upload_plugin = self.config.settings.plugins.post_upload
        if not post_upload_plugin:
            return

        record = self.config.plugin_manager.get(post_upload_plugin)
        if not record or record.definition.post_upload is None:
            return

        try:
            self.config.plugin_manager.run_post_upload(
                post_upload_plugin,
                PostUploadRequest(
                    config=self.config,
                    context=context,
                    tracker=cur_tracker,
                    torrent_file=torrent_path,
                    reporter=UploadReporter(
                        append_text=queued_text_update,
                        replace_last_line=queued_text_update_replace_last_line,
                        set_progress=self.progress_bar_cb or (lambda _value: None),
                    ),
                    outcome=outcome,
                    error=error,
                    source_available=_media_source_available(context.media_input),
                ),
            )
        except Exception as plugin_error:
            # Deliberately every exception, not just `PluginExecutionError`.
            # Anything escaping here lands in the generic handler around the
            # upload block, which stamps `MAY_HAVE_UPLOADED` over an outcome
            # that was already established -- so a notifier plugin raising
            # `ValueError` would turn a tracker that provably failed into one
            # nobody can account for, and take its prepared work with it.
            LOG.error(
                LOG.LOG_SOURCE.BE,
                f"Post-upload plugin failed for {cur_tracker}: "
                f"{scrub_secrets(str(plugin_error))}",
            )

    def handle_images_for_trackers(
        self,
        context: ProcessingContext,
        process_dict: dict[str, Any],
        queued_text_update: Callable[[str], None],
        progress_bar_cb: Callable[[float], None],
        image_retry_cb: Callable[[ImageUploadFailure], ImageRetryDecision]
        | None = None,
    ) -> dict[TrackerSelection, dict[int, ImageUploadData]]:
        """
        Handles the uploading of images for various trackers based on the provided process dictionary.

        This function determines the image sources and destinations, downloads images if necessary,
        and uploads them to the specified image hosts.

        Images are tracked by *position* in this run's sorted screenshot list
        rather than as an all-or-nothing batch, because a position is the unit
        a host actually fails at: three images out of twelve is the ordinary
        shape of a bad upload. Holding positions lets one mechanism serve three
        jobs that used to have nothing in common -- the first upload, a retry
        of only what failed, and topping up a saved job whose stored URLs cover
        part of the set.

        Args:
            context (ProcessingContext): The processing context containing state data.
            process_dict (dict[str, Any]): A dictionary containing tracker-specific data,
                including image hosting information.
            queued_text_update (Callable[[str], None]): A callback function to update the UI
                or log messages related to the upload process.
            progress_bar_cb (Callable[[float], None]): A callback function to track
                the progress of the torrent generation.
            image_retry_cb: Asked what to do about a host that left gaps. None
                is the headless contract the job queue uses: with nobody to
                ask, the run fails on the gap exactly as it always did.

        Returns:
            dict[TrackerSelection, dict[int, ImageUploadData]]: A dictionary mapping trackers to their
            corresponding uploaded image data.
        """
        to_image_hosts: set[ImageHostRef] = set()
        to_url = False
        tracker_to_host_map: dict[TrackerSelection, ImageHostRef | ImageSource] = {}
        img_from: ImageSource | None = None
        files_to_upload: Sequence[Path] | None = None

        url_data: dict[TrackerSelection, dict[int, ImageUploadData]] = {}
        # every position this run holds a working URL for, per host
        carried: dict[ImageHostRef, dict[int, ImageUploadData]] = {}

        # build tracker_to_host_map and determine where the images are from/to
        for tracker_name, data in process_dict.items():
            image_host_data = data["image_host_data"]

            if isinstance(image_host_data, ImageUploadFromTo):
                if not img_from:
                    img_from = image_host_data.img_from
                img_to = image_host_data.img_to
                LOG.debug(
                    LOG.LOG_SOURCE.BE,
                    f"Image destination for {tracker_name}: {img_to!r} (from {image_host_data.img_from!r})",
                )
                cur_tracker = TrackerSelection(tracker_name)
                tracker_to_host_map[cur_tracker] = img_to

                # a resumed job may already hold this tracker's uploaded URLs;
                # reuse them rather than putting the same images on the host a
                # second time, but only while the destination still matches. A
                # partial record is carried the same way -- those URLs are
                # real, and only the positions missing from it are uploaded.
                reusable = self._reusable_uploaded_images(context, cur_tracker, img_to)
                if reusable and isinstance(img_to, ImageHostRef):
                    carried.setdefault(img_to, {}).update(reusable)
                    queued_text_update(
                        f"<br /><span>Reusing {len(reusable)} already-uploaded "
                        f"image(s) for <b>{tracker_name}</b></span>"
                    )

                # track the image host to be used for each tracker
                if isinstance(img_to, ImageHostRef) and img_to != DISABLED_HOST:
                    to_image_hosts.add(img_to)
                elif not to_url and img_to is ImageSource.URLS:
                    to_url = True
            else:
                # the tracker cannot be mapped to a destination at all, so it will
                # reach the NFO stage with no images and no other explanation
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"No usable image host data for {tracker_name}, expected ImageUploadFromTo "
                    f"and got {type(image_host_data).__name__}: {image_host_data!r}",
                )

        # A host whose carried URLs already cover the run needs nothing from
        # the upload path -- not even the screenshot files, which a source-less
        # archive no longer has.
        hosts_needing_upload = {
            host
            for host in to_image_hosts
            if not self._uploads_cover_run(context, carried.get(host, {}))
        }

        # handle image host uploads
        if to_image_hosts or to_url:
            queued_text_update(
                '<br /><h3 style="margin-bottom: 0; padding-bottom: 0;">🎥 Image Handling:</h3>'
            )
        if hosts_needing_upload:
            if img_from is ImageSource.URLS:
                queued_text_update(
                    f"<br />Attempting to download {len(context.shared_data.url_data)} user-provided URL(s)",
                )

                if not context.media_input.working_dir:
                    raise FileNotFoundError("Working directory was not found")
                img_output_path = context.media_input.working_dir / "dl_imgs"
                img_downloader = ImageDownloader(
                    context.shared_data.url_data,
                    img_output_path,
                    progress_bar_cb,
                )
                files_to_upload = img_downloader.download_images()
                context.shared_data.loaded_images = files_to_upload

                queued_text_update(
                    f"<br />Successfully downloaded {len(files_to_upload)} user-provided URL(s)",
                )
            else:
                files_to_upload = context.shared_data.loaded_images

            if not files_to_upload:
                # A job that carries URLs for some other host is a job whose
                # screenshots exist -- just not as files this run can send. It
                # would be served by picking one of those hosts, so say which,
                # rather than uploading nothing and calling it a supported
                # outcome. Downloading its own images back off a host to
                # re-upload them elsewhere is deliberately not done.
                servable = sorted(
                    str(host)
                    for host in context.shared_data.uploaded_images_by_host
                    if isinstance(host, ImageHostRef) and host != DISABLED_HOST
                )
                if servable:
                    raise ImageHostError(
                        "No screenshot files are available to upload to "
                        f"{', '.join(sorted(str(host) for host in hosts_needing_upload))}. "
                        "This job already holds uploaded images for "
                        f"{', '.join(servable)} -- select one of those, or "
                        "restore the screenshots it was saved with."
                    )
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"No images available to upload to {len(hosts_needing_upload)} image host(s), "
                    "every tracker will be processed without images",
                )
                queued_text_update(
                    "<br />No images available to upload, continuing without images"
                )

            if files_to_upload:
                # optimize images if enabled
                # if we have generated images and optimization for generated images is enabled
                # or
                # if we don't have user generated images and optimize download/url images is enabled or images
                # are downloaded from URLs
                if (
                    context.shared_data.generated_images
                    and self.config.settings.screenshots.optimize_generated_images
                ) or (
                    not context.shared_data.generated_images
                    and self.config.settings.screenshots.optimize_downloaded_images
                    or img_from is ImageSource.URLS
                ):
                    queued_text_update(
                        f"<br />Optimizing {len(files_to_upload)} image(s)"
                    )
                    try:
                        files_to_upload = self._optimize_images(
                            progress_bar_cb, files_to_upload
                        )
                    except Exception as opt_e:
                        queued_text_update(
                            f"<br />Failed to optimize image(s) ({opt_e})"
                        )

                # Position 3 must mean the same file on a retry as it did on
                # the first attempt. Each uploader sorts its own input, which
                # made the order right by accident; the optimizer hands back a
                # directory listing, which does not. Sorting here makes the
                # order this function's own, and every position below --
                # including the ones named in a failure -- indexes this list.
                files_to_upload = sorted(files_to_upload)
                # `|=`, because switching hosts mid-run introduces a
                # destination this set was built before anyone knew about
                to_image_hosts |= self._upload_images_for_hosts(
                    context=context,
                    hosts=hosts_needing_upload,
                    files=files_to_upload,
                    carried=carried,
                    tracker_to_host_map=tracker_to_host_map,
                    queued_text_update=queued_text_update,
                    progress_bar_cb=progress_bar_cb,
                    image_retry_cb=image_retry_cb,
                )

        # map what each tracker's host ended up holding back onto the tracker
        expected = len(files_to_upload) if files_to_upload else None
        for tracker, img_host in tracker_to_host_map.items():
            if not isinstance(img_host, ImageHostRef) or img_host not in to_image_hosts:
                LOG.debug(
                    LOG.LOG_SOURCE.BE,
                    f"No uploaded images for {tracker}, its destination {img_host!r} "
                    "was not part of this upload",
                )
                continue
            images = carried.get(img_host, {})
            if expected is None:
                if not images:
                    # Nothing was uploaded and nothing was carried, so there is
                    # no count to hold this host to. The branch above has
                    # already said why, and a tracker with no images is a
                    # supported outcome.
                    LOG.debug(
                        LOG.LOG_SOURCE.BE,
                        f"No uploaded images for {tracker}, nothing was sent to "
                        f"{img_host!r} and nothing was carried",
                    )
                    continue
                images = dict(sorted(images.items()))
            else:
                # A gap is a missing key in `carried`, but
                # `assert_all_images_uploaded` reads a failure as an entry that
                # is present without a URL. Pad them back so it names the same
                # positions it always has. Union rather than comprehension, so
                # a saved job carrying more URLs than this run has screenshots
                # keeps the extras instead of having them truncated away.
                gaps = {index: ImageUploadData(None, None) for index in range(expected)}
                images = dict(sorted((gaps | images).items()))
            assert_all_images_uploaded(str(tracker), images)
            url_data[tracker] = images

        # using URLs as is
        if to_url:
            url_host_count = 0
            for tracker, img_host in tracker_to_host_map.items():
                if img_host is ImageSource.URLS:
                    tracker_url_data = {
                        i: img_data
                        for i, img_data in enumerate(context.shared_data.url_data)
                    }
                    assert_all_images_uploaded(str(tracker), tracker_url_data)
                    url_data[tracker] = tracker_url_data
                    url_host_count += 1

            queued_text_update(
                f"<br />Using {len(context.shared_data.url_data)} URLs for {url_host_count} tracker(s)",
            )

        # trackers missing here reach the NFO stage with no images, which is a
        # supported outcome but an easy one to mistake for a failure, so say so
        without_images = [
            str(TrackerSelection(tracker_name))
            for tracker_name in process_dict
            if TrackerSelection(tracker_name) not in url_data
        ]
        if without_images:
            LOG.info(
                LOG.LOG_SOURCE.BE,
                f"Tracker(s) with no images: {', '.join(without_images)}",
            )
        LOG.debug(
            LOG.LOG_SOURCE.BE,
            "Image handling resolved "
            f"{ {str(tracker): len(imgs) for tracker, imgs in url_data.items()} }",
        )

        # Record what ended up where, so a job saved after this point can reuse
        # these URLs instead of putting the same screenshots on the host again.
        for tracker, images in url_data.items():
            host = tracker_to_host_map.get(tracker)
            if host is None or not images:
                continue
            context.shared_data.uploaded_images[tracker] = _usable_uploads(images)
            context.shared_data.uploaded_image_hosts[tracker] = host

        return url_data

    def _upload_images_for_hosts(
        self,
        *,
        context: ProcessingContext,
        hosts: set[ImageHostRef],
        files: Sequence[Path],
        carried: dict[ImageHostRef, dict[int, ImageUploadData]],
        tracker_to_host_map: dict[TrackerSelection, ImageHostRef | ImageSource],
        queued_text_update: Callable[[str], None],
        progress_bar_cb: Callable[[float], None],
        image_retry_cb: Callable[[ImageUploadFailure], ImageRetryDecision] | None,
        record: dict[ImageHostRef | ImageSource, dict[int, ImageUploadData]]
        | None = None,
    ) -> set[ImageHostRef]:
        """Upload every position each host still owes, asking about the gaps.

        Mutates `carried` with the URLs it wins, and `tracker_to_host_map` when
        the user sends a host's trackers somewhere else, so the caller's view
        of where each tracker's images ended up stays true whichever way the
        run got there.

        Returns every host this actually sent to, which is not the set it was
        given: switching hosts names one the caller has never seen, and its
        trackers would otherwise be read as having no images at all.
        """
        if record is None:
            record = context.shared_data.uploaded_images_by_host
        total = len(files)
        default_timeout = self.config.settings.general.timeout
        timeouts: dict[ImageHostRef, int] = {}
        attempt = 0

        def outstanding(host: ImageHostRef) -> tuple[int, ...]:
            have = carried.get(host, {})
            return tuple(index for index in range(total) if index not in have)

        pending = {
            host: positions for host in hosts if (positions := outstanding(host))
        }
        touched: set[ImageHostRef] = set(pending)

        while pending:
            attempt += 1
            queued_text_update(
                f"<br />Uploading {sum(len(p) for p in pending.values())} images to "
                f"{len(pending)} image host(s)",
            )

            async_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(async_loop)
            try:
                upload_results = async_loop.run_until_complete(
                    cancellation.until_cancelled(
                        self.handle_image_upload(
                            pending, files, progress_bar_cb, timeouts
                        )
                    )
                )
            finally:
                async_loop.close()

            LOG.debug(
                LOG.LOG_SOURCE.BE,
                f"Upload results returned for image host(s): {sorted(str(h) for h in upload_results)}",
            )

            # Recorded here, before anything below can raise or the user can
            # cancel. A single failed image used to send
            # `assert_all_images_uploaded` out of this function before any of
            # it was written down, which threw away every host that had just
            # succeeded -- so a later run uploaded all of them again. Only
            # entries that carry a URL are kept: recording the failures too is
            # what let a later run "reuse" three blank images.
            for img_host, host_results in upload_results.items():
                usable = _usable_uploads(host_results)
                if not usable:
                    continue
                carried.setdefault(img_host, {}).update(usable)
                record.setdefault(img_host, {}).update(usable)

            pending = {
                host: missing for host in pending if (missing := outstanding(host))
            }
            if not pending or image_retry_cb is None:
                # No callback is the headless contract: the gaps stay, and the
                # caller's `assert_all_images_uploaded` reports them.
                return touched

            for host in tuple(pending):
                missing = pending[host]
                waiting = tuple(
                    tracker
                    for tracker, destination in tracker_to_host_map.items()
                    if destination == host
                )
                message = (
                    f"{len(missing)} of {total} image uploads failed for {host} "
                    f"(positions: {', '.join(str(index) for index in missing)})"
                )
                queued_text_update(
                    f'<br /><span style="font-weight: bold; color: red;">{message}</span>'
                )
                decision = image_retry_cb(
                    ImageUploadFailure(
                        host=host,
                        trackers=waiting,
                        failed_positions=missing,
                        total=total,
                        attempt=attempt,
                        automatic_attempts=IMAGE_UPLOAD_ATTEMPTS,
                        timeout=timeouts.get(host, default_timeout),
                        message=message,
                    )
                )

                if decision.action is ImageRetryAction.CANCEL:
                    raise ProcessCancelled(
                        f"Cancelled after images failed to upload to {host}"
                    )

                if (
                    decision.action is ImageRetryAction.SWITCH_HOST
                    and decision.host
                    and decision.host != host
                ):
                    self._switch_image_host(
                        context=context,
                        old_host=host,
                        new_host=decision.host,
                        waiting=waiting,
                        tracker_to_host_map=tracker_to_host_map,
                        queued_text_update=queued_text_update,
                    )
                    del pending[host]
                    touched.add(decision.host)
                    # Everything, not just `missing`: the new host holds none
                    # of this run's images, so the positions the old host did
                    # manage still have to get there.
                    remaining = outstanding(decision.host)
                    if remaining:
                        pending[decision.host] = remaining
                    if decision.timeout:
                        timeouts[decision.host] = decision.timeout
                    continue

                if decision.timeout:
                    timeouts[host] = decision.timeout

        return touched

    @staticmethod
    def _switch_image_host(
        *,
        context: ProcessingContext,
        old_host: ImageHostRef,
        new_host: ImageHostRef,
        waiting: Sequence[TrackerSelection],
        tracker_to_host_map: dict[TrackerSelection, ImageHostRef | ImageSource],
        queued_text_update: Callable[[str], None],
    ) -> None:
        """Point every tracker on `old_host` at `new_host` instead.

        The run's own map and the shared selection are both updated: the first
        decides where the images are uploaded now, the second is what a job
        saved or archived afterwards records, and a job that remembered the
        host the user just abandoned would walk straight back into it.
        """
        for tracker in waiting:
            tracker_to_host_map[tracker] = new_host
            selection = context.shared_data.tracker_image_hosts.get(tracker)
            if selection:
                context.shared_data.tracker_image_hosts[tracker] = ImageUploadFromTo(
                    selection.img_from, new_host
                )
        LOG.info(
            LOG.LOG_SOURCE.BE,
            f"Image host switched from {old_host} to {new_host} for "
            f"{', '.join(str(tracker) for tracker in waiting)}",
        )
        queued_text_update(
            f"<br /><span>Sending images for <b>"
            f"{', '.join(str(tracker) for tracker in waiting)}</b> to "
            f"<b>{new_host}</b> instead</span>"
        )

    def _record_template_fingerprints(
        self, process_dict: dict[str, Any], context: ProcessingContext
    ) -> None:
        """Note each NFO template's contents at the moment it was rendered.

        A prepared job's frozen NFO deliberately beats a template edited
        afterwards; this is only so the load path can say *which* template moved
        rather than letting the difference go unnoticed.
        """
        context.shared_data.template_fingerprints.clear()
        for tracker_name in process_dict:
            name = self._nfo_template(tracker_name)
            if not name:
                continue
            template = self.template_selector_be.read_template(name=name)
            if template:
                context.shared_data.template_fingerprints[name] = template_fingerprint(
                    template
                )

    @staticmethod
    def _uploads_cover_run(
        context: ProcessingContext, images: Mapping[int, ImageUploadData]
    ) -> bool:
        """Whether `images` accounts for every screenshot this run works with."""
        if not images:
            return False
        expected = _expected_image_count(context)
        return expected is None or len(images) >= expected

    @staticmethod
    def _reusable_uploaded_images(
        context: ProcessingContext,
        tracker: TrackerSelection,
        destination: ImageHostRef | ImageSource,
    ) -> dict[int, ImageUploadData] | None:
        """Previously uploaded images for `tracker`, when still valid.

        Only a real image host is worth reusing: a URL passthrough uploads
        nothing, and `DISABLED` has nothing to reuse. Reuse also requires the
        destination to be unchanged -- otherwise the stored URLs point at a
        host the user has since moved this tracker away from.

        The tracker's own record is consulted first, then the job's by-host
        record. The second is what serves a tracker added *after* the run that
        uploaded the images: the URLs are the host's, not the tracker's, so a
        tracker pointed at a host this job already uploaded to has nothing to
        gain from sending the same screenshots again -- and an archive whose
        local copies are gone has nothing to send.

        Only entries that carry a URL come back, so what is returned may cover
        part of the set rather than all of it. Records written before that
        filter existed -- and restored by `jobs.codec` -- hold the failures
        too, and reusing one of those is how a run that reported three failed
        uploads went on to publish three blank images.
        """
        if not isinstance(destination, ImageHostRef) or destination == DISABLED_HOST:
            return None
        # `==`, not `is`: a destination is a value now, and two refs naming
        # the same host are equal without being the same object
        if context.shared_data.uploaded_image_hosts.get(tracker) == destination:
            images = _usable_uploads(context.shared_data.uploaded_images.get(tracker))
            if images:
                return images
        by_host = _usable_uploads(
            context.shared_data.uploaded_images_by_host.get(destination)
        )
        return by_host or None

    def _optimize_images(
        self, progress_bar_cb: Callable[[float], None], files_to_upload: Sequence[Path]
    ) -> Sequence[Path]:
        """Optimizes images and returns the optimized images in a list"""

        def img_optimizer_job_done_callback(
            _png_path: Path, completed: int, total: int
        ) -> None:
            progress_bar_cb(completed / total * 100)

        image_optimizer = MultiProcessImageOptimizer(
            on_job_done=img_optimizer_job_done_callback,
            cpu_fraction=self.config.settings.screenshots.optimize_downloaded_images_percentage,
        )
        img_opt_output_dir = files_to_upload[0].parent / "optimized"
        try:
            optimized_files = image_optimizer.process_jobs(
                files_to_upload, img_opt_output_dir
            )
        except Exception:
            # clean up extra images if failed
            shutil.rmtree(img_opt_output_dir, ignore_errors=True)
            raise
        return optimized_files

    async def handle_image_upload(
        self,
        pending: Mapping[ImageHostRef, Sequence[int]],
        filepaths: Sequence[Path],
        progress_bar_cb: Callable[[float], None],
        timeouts: Mapping[ImageHostRef, int] | None = None,
    ) -> dict[ImageHostRef, dict[int, ImageUploadData]]:
        """
        Uploads each host's outstanding positions concurrently.

        `pending` names positions in `filepaths` rather than files, because a
        retry sends only the handful that failed and their URLs still have to
        land back where they belong. The results come back keyed the same way,
        so nothing above here re-derives the mapping.

        Args:
            pending: Positions in `filepaths` each image host still owes.
            filepaths: This run's sorted screenshot list, which every position
                indexes.
            progress_bar_cb (Callable[[float], None): Callback function to track upload progress.
            timeouts: Per-host override of the configured network timeout,
                for a retry the user chose to give more room.

        Returns:
            dict[ImageHostRef, dict[int, ImageUploadData]]: A mapping of image hosts to
            uploaded image data, keyed by position.
        """

        def progress_callback(_job: str, _ind: float, overall: float) -> None:
            progress_bar_cb(overall)

        image_uploader = ImageUploader(progress_signal=progress_callback)

        host_to_job: dict[ImageHostRef, str] = {}

        # register image hosts and their corresponding uploaders
        self._register_image_hosts(
            pending, filepaths, image_uploader, host_to_job, timeouts or {}
        )

        # start all jobs and wait for results
        results = await image_uploader.start_jobs()

        # map uploaded URLs back to the positions they were sent for
        uploaded_urls = self._map_uploaded_urls(host_to_job, pending, results)

        return uploaded_urls

    def _register_image_hosts(
        self,
        pending: Mapping[ImageHostRef, Sequence[int]],
        filepaths: Sequence[Path],
        image_uploader: ImageUploader,
        host_to_job: dict[ImageHostRef, str],
        timeouts: Mapping[ImageHostRef, int],
    ) -> None:
        """
        Registers image hosts and associates them with upload jobs.

        Args:
            pending: Positions in `filepaths` each image host still owes.
            filepaths: This run's sorted screenshot list.
            image_uploader (ImageUploader): The image uploader instance.
            host_to_job (dict): Dictionary mapping image hosts to job IDs.
            timeouts: Per-host override of the configured network timeout.
        """
        for img_host, positions in pending.items():
            if img_host in host_to_job or not positions:
                continue

            uploader = self._get_uploader_for_host(img_host)
            # `key()`, not `str()`: two Chevereto instances may carry the same
            # user-chosen label, and would then collide in the uploader registry
            image_uploader.register_uploader(img_host.key(), uploader)

            host_to_job[img_host] = image_uploader.add_job(
                img_host.key(),
                ImageUploadRequest(
                    filepaths=[filepaths[index] for index in positions],
                    # Image hosts used to set no timeout at all and inherit
                    # aiohttp's five-minute default, so a host that stopped
                    # answering held the whole run.
                    timeout=timeouts.get(
                        img_host, self.config.settings.general.timeout
                    ),
                ),
            )

    def _get_uploader_for_host(self, img_host: ImageHostRef) -> BaseImageHostUploader:
        """
        Retrieves the appropriate uploader instance for a given image host.

        Args:
            img_host (ImageHostRef): The image host, including which Chevereto
                instance is meant when the kind holds several.

        Returns:
            BaseImageHostUploader: The corresponding uploader instance.

        Raises:
            ImageHostError: If the image host is unsupported.
        """
        kind = img_host.kind
        if kind is ImageHost.CHEVERETO_V4:
            return self._create_chevereto_v4_uploader(img_host)
        elif kind is ImageHost.CHEVERETO_V3:
            return self._create_chevereto_v3_uploader(img_host)
        elif kind is ImageHost.IMAGE_BOX:
            return ImageBoxUploader()
        elif kind is ImageHost.IMAGE_BB:
            return self._create_imgbb_uploader()
        elif kind is ImageHost.ONLY_IMAGE:
            return self._create_onlyimage_uploader()
        elif kind is ImageHost.PIXHOST:
            return PixhostUploader()
        elif kind is ImageHost.LENSDUMP:
            return self._create_lensdump_uploader()
        elif kind is ImageHost.PLUGIN:
            return self._get_plugin_image_host_uploader()
        else:
            raise ImageHostError(f"Unsupported image host: {img_host}")

    def _resolve_chevereto_instance(
        self, img_host: ImageHostRef, instances: Sequence[PayloadT]
    ) -> PayloadT:
        """The configured instance `img_host` names.

        A job or a per-tracker selection can outlive the instance it points at,
        so say which one went missing rather than failing on a blank credential.
        """
        for instance in instances:
            if instance.instance_id == img_host.instance_id:
                return instance
        raise ImageHostError(
            f"Image host '{img_host}' is no longer configured. Add it back under "
            "Settings > Screenshots > Image Hosts, or pick another host."
        )

    def _get_plugin_image_host_uploader(self) -> BaseImageHostUploader:
        """Retrieve the plugin configured as the image host uploader.

        Raises:
            ImageHostError: If plugins are disabled, none is configured, or the
                configured plugin is not currently loaded.
        """
        if not self.config.settings.general.enable_plugins:
            raise ImageHostError("External plugins are disabled")

        plugin_id = self.config.settings.plugins.image_host_uploader
        if not plugin_id:
            raise ImageHostError("No plugin configured for image host uploads")

        record = self.config.plugin_manager.get(plugin_id)
        if not record or record.definition.image_host_uploader is None:
            raise ImageHostError(
                f"Configured image host plugin '{plugin_id}' is not available"
            )
        return record.definition.image_host_uploader

    def _create_chevereto_v4_uploader(
        self, img_host: ImageHostRef
    ) -> CheveretoV4Uploader:
        """
        Creates an uploader instance for one configured Chevereto V4 site.

        Returns:
            CheveretoV4Uploader: The uploader instance.

        Raises:
            ImageHostError: If the instance is gone or its credentials are missing.
        """
        chv4_payload = self._resolve_chevereto_instance(
            img_host, self.config.settings.image_hosts.chevereto_v4
        )
        if not chv4_payload.api_key or not chv4_payload.base_url:
            raise ImageHostError(
                f"Missing 'API Key' or 'Base URL' for Chevereto v4 host '{img_host}'."
            )
        return CheveretoV4Uploader(
            api_key=chv4_payload.api_key,
            url=chv4_payload.base_url,
            host_name=str(img_host),
        )

    def _create_chevereto_v3_uploader(
        self, img_host: ImageHostRef
    ) -> CheveretoV3Uploader:
        """
        Creates an uploader instance for one configured Chevereto V3 site.

        Returns:
            CheveretoV3Uploader: The uploader instance.

        Raises:
            ImageHostError: If the instance is gone or its credentials are missing.
        """
        chv3_payload = self._resolve_chevereto_instance(
            img_host, self.config.settings.image_hosts.chevereto_v3
        )
        if (
            not chv3_payload.base_url
            or not chv3_payload.user
            or not chv3_payload.password
        ):
            raise ImageHostError(
                f"Missing credentials for Chevereto v3 host '{img_host}'."
            )
        return CheveretoV3Uploader(
            base_url=chv3_payload.base_url,
            user=chv3_payload.user,
            password=chv3_payload.password,
        )

    def _create_imgbb_uploader(self) -> ImageBBUploader:
        """
        Creates an uploader instance for ImageBB.

        Returns:
            ImageBBUploader: The uploader instance.

        Raises:
            ImageHostError: If required credentials are missing.
        """
        imgbb_payload = self.config.settings.image_hosts.image_bb
        if not imgbb_payload.api_key or not imgbb_payload.base_url:
            raise ImageHostError("Missing 'API Key' for ImageBB.")
        return ImageBBUploader(api_key=imgbb_payload.api_key)

    def _create_onlyimage_uploader(self) -> OnlyImageUploader:
        """
        Creates an uploader instance for OnlyImage.

        Returns:
            OnlyImageUploader: The uploader instance.

        Raises:
            ImageHostError: If required credentials are missing.
        """
        only_image_payload = self.config.settings.image_hosts.only_image
        if not only_image_payload.api_key:
            raise ImageHostError("Missing 'API Key' for OnlyImage.")
        return OnlyImageUploader(api_key=only_image_payload.api_key)

    def _create_lensdump_uploader(self) -> LensdumpUploader:
        """
        Creates an uploader instance for Lensdump.

        Returns:
            LensdumpUploader: The uploader instance.

        Raises:
            ImageHostError: If required credentials are missing.
        """
        lensdump_payload = self.config.settings.image_hosts.lensdump
        if not lensdump_payload.api_key:
            raise ImageHostError("Missing 'API Key' for Lensdump.")
        return LensdumpUploader(api_key=lensdump_payload.api_key)

    def _map_uploaded_urls(
        self,
        host_to_job: Mapping[ImageHostRef, str],
        pending: Mapping[ImageHostRef, Sequence[int]],
        results: Mapping[str, dict[int, ImageUploadData]],
    ) -> dict[ImageHostRef, dict[int, ImageUploadData]]:
        """
        Re-keys one upload's results from batch offsets to run positions.

        An uploader answers with indexes into the list it was handed, so a
        retry of positions 3, 6 and 11 comes back as 0, 1 and 2. Left that way
        it would overwrite the first three images of the set.

        Args:
            host_to_job (dict): Mapping of image hosts to job IDs.
            pending: Positions each host was asked for, in the order they were sent.
            results (Mapping[str, dict[int, ImageUploadData]]): The upload results.

        Returns:
            dict[ImageHostRef, dict[int, ImageUploadData]]: The mapped results.
        """
        mapped: dict[ImageHostRef, dict[int, ImageUploadData]] = {}
        for host, job_id in host_to_job.items():
            positions = pending[host]
            mapped[host] = {
                positions[offset]: data
                for offset, data in results.get(job_id, {}).items()
                if 0 <= offset < len(positions)
            }
        return mapped

    def _prepare_base_torrent(
        self,
        working_dir: Path,
        media_input: Path,
        carried_torrent: Path | None,
        queued_text_update: Callable[[str], None],
        input_is_directory: bool | None = None,
    ) -> Path:
        """Put a neutral base torrent in place for every tracker to clone.

        The base lives at the run folder's root rather than in a tracker's
        directory, both because it belongs to no tracker and because tracker
        artifacts sit one level down (see `tracker_run_data.tracker_output_dir`)
        -- keeping it out of the `*/<stem>.torrent` glob that a saved job uses
        to find its clone source.

        A carried base is copied in and neutralized rather than used where it
        lies, so this path is the single answer to "where is the base": a
        resumed job that gets re-saved keeps one, and the job's own stored file
        is never mutated.
        """
        base_path = working_dir / (
            f"{release_stem(media_input, input_is_directory)}{BASE_TORRENT_SUFFIX}"
        )

        if carried_torrent:
            try:
                return neutralize_base(carried_torrent, base_path)
            except Exception as neutralize_error:
                # Better to spend the hash than to stamp from a base we could
                # not confirm is free of another tracker's identity.
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"Could not reuse the torrent saved with this job "
                    f"({neutralize_error}); re-hashing instead",
                )
                queued_text_update(
                    '<br /><span style="color: red;">Could not reuse the saved '
                    f"torrent: {neutralize_error} (re-hashing)</span>"
                )

        exponent = piece_exponent(content_size(media_input))
        piece_size = 1 << exponent
        piece_size_label = (
            f"{piece_size // (1024**2)} MiB"
            if piece_size >= 1024**2
            else f"{piece_size // 1024} KiB"
        )
        queued_text_update(f"<br /><span>Piece size: {piece_size_label}</span>")

        # try mkbrr first if enabled, fallback to torf if not available or on error
        try:
            if self.config.settings.dependencies.enable_mkbrr and (
                self.config.settings.dependencies.mkbrr
                and self.config.settings.dependencies.mkbrr.exists()
            ):
                queued_text_update(
                    '<br /><span>Generating torrent with <span style="font-weight: bold;">'
                    "mkbrr</span></span>"
                )
                mkbrr_generate_torrent(
                    mkbrr_path=self.config.settings.dependencies.mkbrr,
                    path=media_input,
                    output_path=base_path,
                    piece_exponent=exponent,
                    cb=self.mkbrr_torrent_gen_cb,
                )
                return base_path
            else:
                raise Exception("mkbrr not configured or not found")
        except Exception as mkbrr_error:
            if cancellation.cancelled():
                base_path.unlink(missing_ok=True)
                cancellation.raise_if_cancelled()
            # only show error if mkbrr was available but failed
            if (
                self.config.settings.dependencies.enable_mkbrr
                and self.config.settings.dependencies.mkbrr
            ):
                queued_text_update(
                    f'<br /><span style="color: red;">mkbrr failed: {mkbrr_error} '
                    "(falling back to torf)</span>"
                )

            queued_text_update(
                '<br /><span>Generating torrent with <span style="font-weight: bold;">'
                "torf</span></span>"
            )
            # Same explicit exponent as mkbrr would have used, so the fallback
            # produces an identically shaped torrent rather than a differently
            # shaped one.
            torrent = generate_torrent(
                path=media_input,
                piece_exponent=exponent,
                cb=self.torrent_gen_cb,
            )
            return write_torrent(torrent, base_path)

    def upload(
        self,
        tracker: TrackerSelection,
        torrent_file: Path,
        nfo: str,
        tracker_title: str,
        context: ProcessingContext,
        release_info: SeriesReleaseInfo,
        *,
        client: SpeedApp | Anthelion | None = None,
    ) -> Path | bool | str | None:
        first_file = context.media_input.require_first_file()
        mediainfo_obj = context.media_input.require_mediainfo(first_file)
        media_search_obj = context.media_search
        media_type = context.media_input.require_media_type()
        if media_type is MediaType.SERIES and tracker in UNSUPPORTED_SERIES_TRACKERS:
            raise TrackerError(f"{tracker} does not support series uploads yet")
        # backstop for paths that skip the series match stage (restored
        # jobs): UNIT3D rejects a TV upload outright when
        # season_number/episode_number are absent, so fail here with the same
        # explanation rather than letting the payload go out incomplete.
        if media_type is MediaType.SERIES and tracker in UNIT3D_TRACKERS:
            missing_message = describe_missing_upload_fields(release_info)
            if missing_message:
                raise TrackerError(f"{tracker}: {missing_message}")
        input_path = first_file
        if media_type is not MediaType.SERIES:
            input_path = context.media_input.require_input_path()
        disc = upload_disc_release(context)
        # backstop for a run that skipped tracker selection (a restored job)
        if disc is not None and not supports_disc(
            tracker, disc.disc_type, image=disc.image
        ):
            raise TrackerError(disc_refusal(tracker, disc.disc_type, image=disc.image))

        if tracker is TrackerSelection.TORRENT_LEECH:
            announce_key = self.config.settings.trackers.torrent_leech.torrent_passkey
            if not announce_key:
                raise TrackerError("Missing announce key for TorrentLeech")
            return tl_upload(
                disc=disc,
                announce_key=announce_key,
                nfo=nfo,
                tracker_title=tracker_title,
                torrent_file=torrent_file,
                mediainfo_obj=mediainfo_obj,
                media_type=media_type,
                is_pack=release_info.is_pack,
                is_anime=is_anime_release(context.media_input, media_search_obj),
                timeout=self.config.settings.general.timeout,
                imdb_id=media_search_obj.imdb_id,
                tvdb_id=media_search_obj.tvdb_id,
                season=release_info.season,
                episode=release_info.episode_start,
            )
        elif tracker is TrackerSelection.BEYOND_HD:
            bhd_payload = self.config.settings.trackers.beyond_hd
            if not bhd_payload.api_key:
                raise TrackerError("Missing API key for BeyondHD")

            # get edition from shared data
            edition = context.shared_data.dynamic_data.get("edition_override")

            # get localization from override tokens
            override_tokens = context.shared_data.dynamic_data.get(
                "override_tokens", {}
            )
            localization = override_tokens.get("localization")

            return bhd_uploader(
                disc=disc,
                api_key=bhd_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                media_type=media_type,
                imdb_id=media_search_obj.imdb_id,
                tmdb_id=media_search_obj.tmdb_id,
                nfo=nfo,
                is_pack=release_info.is_pack,
                is_special=release_info.is_special,
                internal=bool(bhd_payload.internal),
                live_release=bhd_payload.live_release,
                anonymous=bool(bhd_payload.anonymous),
                promo=bhd_payload.promo,
                timeout=self.config.settings.general.timeout,
                edition=edition,
                localization=localization,
                add_localization_to_custom_edition=bhd_payload.add_localization_to_custom_edition,
                stream_optimized=bhd_payload.stream_optimized,
            )
        elif tracker is TrackerSelection.PASS_THE_POPCORN:
            ptp_payload = self.config.settings.trackers.pass_the_popcorn
            if (
                not ptp_payload.api_user
                or not ptp_payload.api_key
                or not ptp_payload.username
                or not ptp_payload.password
                or not ptp_payload.announce_url
            ):
                raise TrackerError(
                    "PassThePopcorn requires API user, API key, username, password, and announce URL"
                )
            return ptp_uploader(
                disc=disc,
                api_user=ptp_payload.api_user,
                api_key=ptp_payload.api_key,
                username=ptp_payload.username,
                password=ptp_payload.password,
                announce_url=ptp_payload.announce_url,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                nfo=nfo,
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                cookie_dir=self.config.paths.tracker_cookies,
                totp=ptp_payload.totp,
                timeout=self.config.settings.general.timeout,
                prompt_2fa=self.prompt_2fa,
            )
        # Unit3d trackers
        elif tracker is TrackerSelection.REELFLIX:
            rf_payload = self.config.settings.trackers.reelflix
            if not rf_payload.api_key:
                raise TrackerError("Missing API key for ReelFliX")
            return rf_uploader(
                disc=disc,
                media_type=media_type,
                api_key=rf_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(rf_payload.internal),
                anonymous=bool(rf_payload.anonymous),
                personal_release=bool(rf_payload.personal_release),
                stream_optimized=bool(rf_payload.stream_optimized),
                opt_in_to_mod_queue=bool(rf_payload.opt_in_to_mod_queue),
                featured=bool(rf_payload.featured),
                free=bool(rf_payload.free),
                double_up=bool(rf_payload.double_up),
                sticky=bool(rf_payload.sticky),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
            )
        elif tracker is TrackerSelection.AITHER:
            aither_payload = self.config.settings.trackers.aither
            if not aither_payload.api_key:
                raise TrackerError("Missing API key for Aither")
            return aither_uploader(
                disc=disc,
                media_type=media_type,
                api_key=aither_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(aither_payload.internal),
                anonymous=bool(aither_payload.anonymous),
                personal_release=bool(aither_payload.personal_release),
                stream_optimized=bool(aither_payload.stream_optimized),
                opt_in_to_mod_queue=bool(aither_payload.opt_in_to_mod_queue),
                featured=bool(aither_payload.featured),
                free=bool(aither_payload.free),
                double_up=bool(aither_payload.double_up),
                sticky=bool(aither_payload.sticky),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.HUNO:
            huno_payload = self.config.settings.trackers.huno
            if not huno_payload.api_key:
                raise TrackerError("Missing API key for HUNO")
            return huno_uploader(
                disc=disc,
                media_type=media_type,
                api_key=huno_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                nfo=nfo,
                internal=bool(huno_payload.internal),
                anonymous=bool(huno_payload.anonymous),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                episode_number_end=release_info.episode_end,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.LST:
            lst_payload = self.config.settings.trackers.lst
            if not lst_payload.api_key:
                raise TrackerError("Missing API key for LST")
            return lst_uploader(
                disc=disc,
                media_type=media_type,
                api_key=lst_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(lst_payload.internal),
                anonymous=bool(lst_payload.anonymous),
                personal_release=bool(lst_payload.personal_release),
                opt_in_to_mod_queue=bool(lst_payload.mod_queue_opt_in),
                draft_queue_opt_in=bool(lst_payload.draft_queue_opt_in),
                featured=bool(lst_payload.featured),
                free=lst_payload.free,
                double_up=bool(lst_payload.double_up),
                sticky=bool(lst_payload.sticky),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.DARK_PEERS:
            dp_payload = self.config.settings.trackers.dark_peers
            if not dp_payload.api_key:
                raise TrackerError("Missing API key for DarkPeers")
            return dp_uploader(
                disc=disc,
                media_type=media_type,
                api_key=dp_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(dp_payload.internal),
                anonymous=bool(dp_payload.anonymous),
                personal_release=bool(dp_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.SHARE_ISLAND:
            shri_payload = self.config.settings.trackers.share_island
            if not shri_payload.api_key:
                raise TrackerError("Missing API key for ShareIsland")
            return shri_uploader(
                disc=disc,
                media_type=media_type,
                api_key=shri_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(shri_payload.internal),
                anonymous=bool(shri_payload.anonymous),
                personal_release=bool(shri_payload.personal_release),
                opt_in_to_mod_queue=bool(shri_payload.opt_in_to_mod_queue),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.UPLOAD_CX:
            ulcx_payload = self.config.settings.trackers.upload_cx
            if not ulcx_payload.api_key:
                raise TrackerError("Missing API key for UploadCX")
            return ulcx_uploader(
                disc=disc,
                media_type=media_type,
                api_key=ulcx_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(ulcx_payload.internal),
                anonymous=bool(ulcx_payload.anonymous),
                personal_release=bool(ulcx_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.ONLY_ENCODES:
            oe_payload = self.config.settings.trackers.only_encodes
            if not oe_payload.api_key:
                raise TrackerError("Missing API key for OnlyEncodes")
            return oe_uploader(
                disc=disc,
                media_type=media_type,
                api_key=oe_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(oe_payload.internal),
                anonymous=bool(oe_payload.anonymous),
                personal_release=bool(oe_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.HDB:
            hdb_payload = self.config.settings.trackers.hdb
            if not hdb_payload.username or not hdb_payload.passkey:
                raise TrackerError("Missing username or passkey for HDBits")
            if not hdb_payload.session_cookie:
                raise TrackerError(
                    "Missing HDBits session cookie. Paste your logged-in "
                    "session cookie in HDBits tracker settings."
                )
            return hdb_uploader(
                disc=disc,
                username=hdb_payload.username,
                passkey=hdb_payload.passkey,
                session_cookie=hdb_payload.session_cookie,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                media_type=media_type,
                mediainfo_obj=mediainfo_obj,
                tracker_title=tracker_title,
                nfo=nfo,
                imdb_id=media_search_obj.imdb_id,
                tvdb_id=media_search_obj.tvdb_id,
                genre_names=media_search_obj.genre_names,
                internal=bool(hdb_payload.internal),
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
                timeout=self.config.settings.general.timeout,
            )
        elif tracker is TrackerSelection.BLUTOPIA:
            blutopia_payload = self.config.settings.trackers.blutopia
            if not blutopia_payload.api_key:
                raise TrackerError("Missing API key for Blutopia")
            return blu_uploader(
                disc=disc,
                media_type=media_type,
                api_key=blutopia_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(blutopia_payload.internal),
                anonymous=bool(blutopia_payload.anonymous),
                personal_release=bool(blutopia_payload.personal_release),
                opt_in_to_mod_queue=bool(blutopia_payload.opt_in_to_mod_queue),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.SEEDPOOL:
            seedpool_payload = self.config.settings.trackers.seedpool
            if not seedpool_payload.api_key:
                raise TrackerError("Missing API key for SeedPool")
            return sp_uploader(
                disc=disc,
                media_type=media_type,
                api_key=seedpool_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(seedpool_payload.internal),
                anonymous=bool(seedpool_payload.anonymous),
                personal_release=bool(seedpool_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.UTOPIA:
            utp_payload = self.config.settings.trackers.utp
            if not utp_payload.api_key:
                raise TrackerError("Missing API key for UTP")
            return utp_uploader(
                disc=disc,
                media_type=media_type,
                api_key=utp_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(utp_payload.internal),
                anonymous=bool(utp_payload.anonymous),
                personal_release=bool(utp_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.YU_SCENE:
            yuscene_payload = self.config.settings.trackers.yuscene
            if not yuscene_payload.api_key:
                raise TrackerError("Missing API key for Yu-scene")
            return yus_uploader(
                disc=disc,
                media_type=media_type,
                api_key=yuscene_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(yuscene_payload.internal),
                anonymous=bool(yuscene_payload.anonymous),
                personal_release=bool(yuscene_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )
        elif tracker is TrackerSelection.SPEEDAPP:
            if not isinstance(client, SpeedApp):
                client = self._speedapp_client()
            images = _usable_uploads(context.shared_data.uploaded_images.get(tracker))
            return client.upload(
                torrent_file,
                name=tracker_title,
                nfo=nfo,
                media_info=MinimalMediaInfo(first_file).get_full_mi_str(),
                media=media_search_obj,
                screenshots=[
                    image.url for _, image in sorted(images.items()) if image.url
                ],
            )
        elif tracker is TrackerSelection.ANTHELION:
            anthelion_payload = self.config.settings.trackers.anthelion
            if not anthelion_payload.api_key or not anthelion_payload.announce_url:
                raise TrackerError("Anthelion requires an API key and announce URL")
            if not isinstance(client, Anthelion):
                client = self._anthelion_client()
            images = _usable_uploads(context.shared_data.uploaded_images.get(tracker))
            groups = release_groups(context)
            return client.upload(
                torrent_file,
                name=input_path.name,
                nfo=nfo,
                media_info_text=(
                    "" if disc else MinimalMediaInfo(first_file).get_full_mi_str()
                ),
                media_info=mediainfo_obj,
                disc=disc,
                scene=is_scene_release(context),
                genres=context.shared_data.dynamic_data.get(TRACKER_GENRES),
                request_id=(
                    context.shared_data.dynamic_data.get(TRACKER_REQUESTS) or {}
                ).get(tracker.name),
                media=media_search_obj,
                screenshots=[
                    image.url for _, image in sorted(images.items()) if image.url
                ],
                release_group=groups[0] if len(groups) == 1 else None,
                edition=context.shared_data.dynamic_data.get("edition_override"),
                anonymous=bool(anthelion_payload.anonymous),
            )
        elif tracker is TrackerSelection.FEAR_NO_PEER:
            fearnopeer_payload = self.config.settings.trackers.fearnopeer
            if not fearnopeer_payload.api_key:
                raise TrackerError("Missing API key for FearNoPeer")
            return fnp_uploader(
                disc=disc,
                media_type=media_type,
                api_key=fearnopeer_payload.api_key,
                torrent_file=torrent_file,
                input_path=input_path,
                media_file=first_file,
                tracker_title=tracker_title,
                nfo=nfo,
                internal=bool(fearnopeer_payload.internal),
                anonymous=bool(fearnopeer_payload.anonymous),
                personal_release=bool(fearnopeer_payload.personal_release),
                mediainfo_obj=mediainfo_obj,
                media_search_payload=media_search_obj,
                timeout=self.config.settings.general.timeout,
                season_number=release_info.season,
                episode_number=release_info.episode_start,
                season_pack=release_info.is_pack,
            )

    def generate_tracker_title(
        self,
        tracker: TrackerSelection,
        context: ProcessingContext,
        release_info: SeriesReleaseInfo,
    ) -> str | None:
        """The release title one tracker will receive.

        Layout and normalisation come from that tracker's hardcoded entry
        where it has them, and from the user's global title settings
        otherwise. Nothing here reads `TrackerInfo`: a title is a property
        of the tracker's rules and the release, not of the user's settings
        for that tracker.
        """
        global_template = (
            get_tvr_title_token(
                self.config.settings.series, release_info.episode_format
            )
            if release_info.is_series
            else self.config.settings.movie.title_token
        )
        global_colon = (
            self.config.settings.series.title_colon_replace
            if release_info.is_series
            else self.config.settings.movie.title_colon_replace
        )
        user_tokens = {
            k: v
            for k, (v, t) in self.config.settings.user_tokens.tokens.items()
            if TokenSelection(t) is TokenSelection.FILE_TOKEN
        }
        dynamic_range = self.config.settings.global_management.video_dynamic_range

        def render(token_string: str) -> str | None:
            return TokenReplacer(
                media_input_obj=context.media_input,
                token_string=token_string,
                colon_replace=ColonReplace.KEEP,
                media_search_obj=context.media_search,
                flatten=True,
                file_name_mode=False,
                token_type=FileToken,
                unfilled_token_mode=UnfilledTokenRemoval.TOKEN_ONLY,
                edition_override=context.shared_data.dynamic_data.get(
                    "edition_override"
                ),
                frame_size_override=context.shared_data.dynamic_data.get(
                    "frame_size_override"
                ),
                override_tokens=context.shared_data.dynamic_data.get("override_tokens"),
                group_tag=self.config.settings.general.release_group,
                title_clean_rules=self.config.settings.global_management.title_clean_rules,
                user_tokens=user_tokens,
                video_dynamic_range=dynamic_range,
                flat_filters=context.flat_filters,
                custom_edition_info=context.custom_edition_info,
                custom_cut_names=context.custom_cut_names,
                **self._release_info_token_kwargs(
                    release_info,
                    self.config.settings.series.multi_episode_style,
                ),
            ).get_output()

        # Colon handling belongs to the entry, so the replacer is told to
        # keep colons and normalisation applies the rule -- the entry's
        # where it names one, the user's otherwise.
        return render_tracker_title(
            tracker,
            self._release_properties(context, release_info, render("{source}") or ""),
            render=render,
            global_template=global_template,
            global_colon=global_colon,
            custom_strings=dynamic_range.custom_strings if dynamic_range else None,
        )

    @staticmethod
    def resolve_tracker_title(
        tracker: TrackerSelection, generated: str | None, input_path: Path
    ) -> str | None:
        """What a tracker receives when the title came back empty.

        Whether a fallback is permitted is derived from the entry rather
        than declared, which is what stops it firing where it should not:

        - a tracker with a composition is refused, naming itself. A
          hardcoded composition producing nothing means something is
          broken, and failing beats uploading a name its rules reject.
        - a tracker without one falls back to the release name and logs
          that it did. It is rendering the user's global template, where
          the release name is the sensible last resort.

        The old fallback was neither derived nor announced: an empty title
        uploaded the renamed filename with no warning and no log, so a
        malformed rule degraded silently into shipping a filename to a
        tracker with strict naming requirements.
        """
        entry = TITLE_RULES.get(tracker)
        if entry is not None and not entry.has_release_name_field:
            return None
        if generated:
            return generated

        if entry is not None and entry.composition is not None:
            raise TrackerError(
                f"{tracker} has hardcoded title rules that produced no title "
                "for this release. Refusing to upload rather than send a "
                "name its rules would reject."
            )

        # Normalised like any other title. The release name is a filename
        # stem, so it arrives dotted -- which is what SeedPool wants and the
        # opposite of what every other tracker here does.
        fallback = release_stem(input_path)
        if entry is not None:
            fallback = normalise_title(
                fallback, entry.normalisation, global_colon=ColonReplace.KEEP
            )
        LOG.warning(
            LOG.LOG_SOURCE.BE,
            f"{tracker} title rendered empty; falling back to the release "
            f"name '{fallback}'.",
        )
        return fallback

    def _release_properties(
        self,
        context: ProcessingContext,
        release_info: SeriesReleaseInfo,
        source: str,
    ) -> ReleaseProperties:
        """The facts a tracker entry's conditions ask about.

        Every field is a question about the release rather than a rule, so
        answering them here duplicates no tracker's logic. Two are worth
        noting:

        `is_remux` reads the override token, which is the single answer the
        rest of the codebase already uses -- the {remux} token, the codec
        picker and the only_if/unless filters all resolve from it, so a
        composition keyed off it cannot disagree with what is printed.

        `episodes` is derived from the span's ends, and only where the
        release is not the whole season -- see `_is_whole_season`. Every
        span NfoForge produces is contiguous -- the mapper sorts guessit's
        list and keeps first and last -- so the range is exact rather than
        approximate for everything but a hand-built non-contiguous mapping.

        `is_dvd` and `is_optical_source` read the rendered `{source}`, which
        is why it is a parameter rather than something looked up here: an
        entry ordering its components by source must not disagree with the
        source printed beside them. They used to read the override token
        instead, and the token replacer defaults an undetectable source to
        BluRay -- so a run with no source override printed "UHD BluRay" while
        both flags said false, and BeyondHD ordered every one of those titles
        the web way, "1080p BluRay" for a disc. The override is unset more
        often than it sounds: it records that a user *picked* a source, and
        renaming can be off entirely, or the Quality combo can never fire its
        change signal.
        """
        overrides = context.shared_data.dynamic_data.get("override_tokens") or {}
        media_info = None
        if context.media_input.file_list_mediainfo:
            media_info = next(
                iter(context.media_input.file_list_mediainfo.values()), None
            )

        resolution = 0
        if media_info and media_info.video_tracks:
            height = media_info.video_tracks[0].height
            resolution = int(height) if height else 0

        source = source.lower()
        episodes: tuple[int, ...] = ()
        if release_info.episode_start is not None and not self._is_whole_season(
            context, release_info
        ):
            end = release_info.episode_end or release_info.episode_start
            episodes = tuple(range(release_info.episode_start, end + 1))

        return ReleaseProperties(
            is_remux=bool(overrides.get("remux")),
            is_disc=context.media_input.is_disc(),
            is_dvd="dvd" in source,
            is_optical_source="dvd" in source or "bluray" in source,
            resolution=resolution,
            hdr_identity=resolve_hdr_identity(media_info),
            season=release_info.season,
            episodes=episodes,
        )

    @staticmethod
    def _is_whole_season(
        context: ProcessingContext, release_info: SeriesReleaseInfo
    ) -> bool:
        """Whether the release is the season itself rather than episodes of it.

        Only a release covering every episode TVDB lists for the season is
        designated "S01". Anything short of that keeps its range, because
        "S01" on a partial pack claims a whole season the download does not
        contain -- a worse error than a range that is merely more precise
        than it needs to be.

        Completeness is decided on the episode *set*, not the ends: a pack
        of E01-E05 and E07-E10 spans 1 to 10 and is still missing one.

        Two answers are given without asking TVDB. A release spanning more
        than one season is a pack whatever its episodes are, since no single
        episode range describes it. And a season TVDB does not list -- no
        data at all, a failed lookup, a season it does not cover -- is
        unproven rather than complete, so it keeps its range: an empty set
        is a subset of everything, and treating that as complete would put
        "S01" on every release whose lookup failed.
        """
        if not release_info.is_pack or release_info.season is None:
            return False

        if (
            release_info.season_end is not None
            and release_info.season_end != release_info.season
        ):
            return True

        listed = season_episode_numbers(
            context.media_search.tvdb_data,
            release_info.season,
            release_info.episode_order_type_id,
        )
        return bool(listed) and listed <= set(release_info.episode_numbers)

    @staticmethod
    def _release_info_token_kwargs(
        release_info: SeriesReleaseInfo,
        multi_episode_style: MultiEpisodeStyle,
    ) -> dict[str, Any]:
        return {
            "season_number": release_info.season,
            "season_end": release_info.season_end,
            "episode_number": (
                release_info.episode_start if not release_info.is_pack else None
            ),
            "episode_format": release_info.episode_format,
            "multi_episode_style": multi_episode_style,
        }

    def torrent_gen_cb(
        self,
        _torrent: Torrent,
        _filepath: str,
        pieces_done: int,
        pieces_total: int,
    ) -> None:
        if self.progress_bar_cb:
            self.progress_bar_cb(round(pieces_done / pieces_total * 100, 2))

    def mkbrr_torrent_gen_cb(self, progress: int) -> None:
        if self.progress_bar_cb:
            self.progress_bar_cb(progress)

    def _handle_injection(
        self,
        queued_text_update: Callable[[str], None],
        tracker_name: str,
        torrent_path: Path,
        file_input: Path,
        qbittorrent_save_path: str | None = None,
    ) -> None:
        if self.skip_injection:
            queued_text_update(
                f"<br />Not injecting the torrent for {tracker_name} (turned off for this run)"
            )
            return
        for (
            client,
            client_settings,
        ) in self.config.settings.torrent_clients.by_selection().items():
            if client_settings.enabled:
                inj_success, inj_msg = False, "Failed"
                queued_text_update(
                    f"<br />Injecting torrent [Tracker: {tracker_name} | Client: {client}]",
                )
                if client is TorrentClientSelection.QBITTORRENT:
                    if qbittorrent_save_path:
                        queued_text_update(
                            "<br />qBittorrent save location: "
                            f"{escape(qbittorrent_save_path)}"
                        )
                    self._qbit_torrents[tracker_name] = torrent_path
                    inj_success, inj_msg = self.qbittorrent_inject(
                        torrent_path,
                        qbittorrent_save_path,
                    )
                elif client is TorrentClientSelection.DELUGE:
                    inj_success, inj_msg = self.deluge_inject(torrent_path)
                elif client is TorrentClientSelection.RTORRENT:
                    inj_success, inj_msg = self.rtorrent_inject(
                        torrent_path, file_input
                    )
                elif client is TorrentClientSelection.TRANSMISSION:
                    inj_success, inj_msg = self.transmission_inject(torrent_path)
                elif (
                    client is TorrentClientSelection.WATCH_FOLDER
                    and isinstance(client_settings, WatchFolder)
                    and client_settings.path
                ):
                    watch_folder_func = self.watch_folder_inject(
                        Path(torrent_path), tracker_name, client_settings.path
                    )
                    if watch_folder_func:
                        inj_success, inj_msg = watch_folder_func

                queued_text_update(
                    f"<br />{'Completed' if inj_success else 'Failed'}, status: {inj_msg}",
                )

    def qbittorrent_inject(
        self,
        torrent_path: Path,
        save_path: str | None = None,
    ) -> tuple[bool, str]:
        if not self.qbit_client:
            self.qbit_client = QBittorrentClient(
                self.config.settings.torrent_clients.qbittorrent,
                self.config.settings.general.timeout,
            )
            login_success, login_message = self.qbit_client.login()
            if not login_success:
                return False, login_message
        return self.qbit_client.inject_torrent(torrent_path, save_path)

    def _check_seeding(
        self,
        queued_text_update: Callable[[str], None],
        queued_status_update: Callable[[str, str], None],
    ) -> None:
        """Say for each torrent given to qBittorrent whether it seeds.

        A torrent can be added and still not seed, most often because its files
        are not where qBittorrent looks for them. The uploads are done, so
        nothing found here fails anything.
        """
        if not self._qbit_torrents:
            return
        client = self.qbit_client
        if (
            client is None
            or not self.config.settings.torrent_clients.qbittorrent.check_seeding
        ):
            return
        queued_text_update("<br /><span>Checking that qBittorrent is seeding</span>")
        try:
            torrents = {
                name: Torrent.read(path) for name, path in self._qbit_torrents.items()
            }
            hashes = {name: str(item.infohash) for name, item in torrents.items()}
            to_read = sum(item.size for item in torrents.values())
            states = self._wait_for_seeding(
                client,
                set(hashes.values()),
                min(
                    max(SEEDING_WAIT_SECONDS, to_read / SEEDING_CHECK_BYTES_PER_SECOND),
                    SEEDING_LONGEST_WAIT_SECONDS,
                ),
            )
        except Exception as error:
            safe_message = scrub_secrets(str(error))
            LOG.warning(LOG.LOG_SOURCE.BE, f"Seeding check failed: {safe_message}")
            queued_text_update(
                f"<br /><span>Could not check the seeding: {escape(safe_message)}</span>"
            )
            return
        for name, torrent in hashes.items():
            state = states[torrent]
            if state is Seeding.YES:
                queued_text_update(f"<br /><span>{name}: seeding</span>")
                queued_status_update(name, "✅ Complete, seeding")
                continue
            LOG.warning(LOG.LOG_SOURCE.BE, f"{name} is not seeding: {state.value}")
            queued_text_update(
                f"<br /><span>{name}: uploaded, but not seeding: {state.value}</span>"
            )
            queued_status_update(name, f"⚠️ Uploaded, not seeding: {state.value}")

    def _wait_for_seeding(
        self, client: QBittorrentClient, hashes: set[str], longest: float
    ) -> dict[str, Seeding]:
        """Each torrent's state once qBittorrent is done with its files, or as it
        is when the wait is up."""
        started = time.monotonic()
        while True:
            states = client.seeding(hashes)
            waited = time.monotonic() - started
            # one just added passes through other states before it is checked
            unsettled = {
                state
                for state in states.values()
                if state is Seeding.CHECKING
                or (state is not Seeding.YES and waited < SEEDING_SETTLE_SECONDS)
            }
            if not unsettled or waited >= longest or cancellation.cancelled():
                return states
            time.sleep(SEEDING_POLL_SECONDS)

    def deluge_inject(self, torrent_path: Path) -> tuple[bool, str]:
        if not self.deluge_client:
            self.deluge_client = DelugeClient(
                self.config.settings.torrent_clients.deluge,
                self.config.settings.general.timeout,
            )
            self.deluge_client.login()
        return self.deluge_client.inject_torrent(torrent_path)

    def rtorrent_inject(self, torrent_path: Path, file_path: Path) -> tuple[bool, str]:
        if not self.rtorrent_client:
            self.rtorrent_client = RTorrentClient(
                self.config.settings.torrent_clients.rtorrent,
                self.config.settings.general.timeout,
            )
        return self.rtorrent_client.inject_torrent(torrent_path, file_path, True)

    def transmission_inject(self, torrent_path: Path) -> tuple[bool, str]:
        if not self.transmission_client:
            self.transmission_client = TransmissionClient(
                self.config.settings.torrent_clients.transmission,
                self.config.settings.general.timeout,
            )
        return self.transmission_client.inject_torrent(torrent_path)

    def watch_folder_inject(
        self, torrent_path: Path, tracker_name: str, client_path: Path
    ) -> tuple[bool, str] | None:
        moved_file = Path(
            shutil.copy(
                torrent_path,
                client_path
                / Path(
                    torrent_path.stem
                    + f"_nf_{tracker_name.lower()}_{self.watch_folder_counter}.torrent"
                ),
            )
        )
        self.watch_folder_counter += 1
        if moved_file.exists():
            return True, f"File copied to watch folder ({moved_file.name})"
        return None

    def disconnect_from_clients(self) -> None:
        for client in (
            self.qbit_client,
            self.deluge_client,
            self.rtorrent_client,
            self.transmission_client,
        ):
            if client and client in self.clients_can_logout:
                client.logout()
            client = None
        self.watch_folder_counter = 0
