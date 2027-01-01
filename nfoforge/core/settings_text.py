"""What a profile's settings are called on a form, and what they do.

A setting's key is enough for most labels (`profile_settings.label`); these are
the ones it is not enough for, and explanations. A `*` stands
for any one table name, e.g. every tracker.
"""

from __future__ import annotations

from collections.abc import Mapping

from nfoforge.backend.trackers.media_support import RETURNS_ITS_TORRENT
from nfoforge.enums.image_host import ImageHost
from nfoforge.enums.tracker_selection import TrackerSelection

TRACKER_TABLES: Mapping[str, TrackerSelection] = {
    "torrent_leech": TrackerSelection.TORRENT_LEECH,
    "beyond_hd": TrackerSelection.BEYOND_HD,
    "pass_the_popcorn": TrackerSelection.PASS_THE_POPCORN,
    "reelflix": TrackerSelection.REELFLIX,
    "aither": TrackerSelection.AITHER,
    "huno": TrackerSelection.HUNO,
    "lst": TrackerSelection.LST,
    "dark_peers": TrackerSelection.DARK_PEERS,
    "shareisland": TrackerSelection.SHARE_ISLAND,
    "uploadcx": TrackerSelection.UPLOAD_CX,
    "only_encodes": TrackerSelection.ONLY_ENCODES,
    "hdb": TrackerSelection.HDB,
    "blutopia": TrackerSelection.BLUTOPIA,
    "seedpool": TrackerSelection.SEEDPOOL,
    "utp": TrackerSelection.UTOPIA,
    "yuscene": TrackerSelection.YU_SCENE,
    "fearnopeer": TrackerSelection.FEAR_NO_PEER,
    "speedapp": TrackerSelection.SPEEDAPP,
    "anthelion": TrackerSelection.ANTHELION,
}
"""Each tracker's table under `[tracker]`."""

GROUP_TITLES: Mapping[str, str] = {
    **{f"tracker.{key}": str(name) for key, name in TRACKER_TABLES.items()},
    "tracker.settings": "Upload order",
    "torrent_client.qbittorrent": "qBittorrent",
    "torrent_client.deluge": "Deluge",
    "torrent_client.rtorrent": "rTorrent",
    "torrent_client.transmission": "Transmission",
    "torrent_client.*.specific_params": "Client options",
    "image_hosts.image_bb": str(ImageHost.IMAGE_BB),
    "image_hosts.image_box": str(ImageHost.IMAGE_BOX),
    "image_hosts.only_image": str(ImageHost.ONLY_IMAGE),
    "image_hosts.pixhost": str(ImageHost.PIXHOST),
    "image_hosts.lensdump": str(ImageHost.LENSDUMP),
    "global_management.video_dynamic_range": "Dynamic range in names",
    "global_management.video_dynamic_range.resolutions": "Show it for",
    "global_management.video_dynamic_range.hdr_types": "Types to show",
    "global_management.video_dynamic_range.custom_strings": "Written as",
}

LABELS: Mapping[str, str] = {
    "api_keys.tmdb_api_key": "TMDB API key",
    "libraries.instances": "Radarr, Sonarr and Scryer",
    "enc0re.instances": "Enc0re",
    "general.releasers_name": "Releaser's name",
    "general.release_group": "Release group",
    "general.media_search_mode": "Search for",
    "general.timeout": "Network timeout (seconds)",
    "general.log_total": "Log files to keep",
    "general.working_dir": "Working folder",
    "general.review_uploads": "Review each upload before it goes out",
    "general.release_folder": "Folder for new releases",
    "general.release_folder_preset": "Preset for new releases",
    "general.webhook_url": "Webhook for notifications",
    "torrent_client.*.specific_params.check_seeding": "Check that it seeds",
    "torrent_client.*.host": "Address",
    "torrent_client.*.user": "User name",
    "torrent_client.*.specific_params.auth_mode": "Log in with",
    "torrent_client.*.specific_params.save_path_mode": "Save path",
    "torrent_client.*.specific_params.path": "Folder",
    "torrent_client.*.specific_params.verify_tls": "Check its certificate",
    "torrent_client.*.specific_params.ca_bundle": "Certificates to trust",
    "general.link_folder": "Seed hard links from",
    "general.send_folder": "Send releases to",
    "general.check_for_updates": "Look for new versions",
    "general.check_scene": "Look scene releases up on srrDB and NGP.re",
    "dependencies.ffmpeg": "FFmpeg",
    "dependencies.ffprobe": "FFprobe",
    "dependencies.frame_forge": "FrameForge",
    "dependencies.mkbrr": "mkbrr",
    "dependencies.enable_mkbrr": "Make torrents with mkbrr",
    "dependencies.bdinfo": "BDInfo",
    "dependencies.dovi_tool": "dovi_tool",
    "dependencies.hdr10plus_tool": "hdr10plus_tool",
    "dependencies.rclone": "rclone",
    "tracker.settings.tracker_order": "Trackers",
    "tracker.*.upload_enabled": "Upload to this tracker",
    "tracker.*.enabled": "Ticked for new uploads",
    "tracker.*.source": "Torrent source",
    "tracker.*.comments": "Torrent comment",
    "tracker.*.banned_groups": "Groups it does not take",
    "tracker.*.url_type": "Screenshot link format",
    "tracker.*.column_s": "Screenshot columns",
    "tracker.*.column_space": "Spaces between columns",
    "tracker.*.row_space": "Lines between rows",
    "tracker.*.alt_2_fa_token": "Alternative 2FA token",
    "tracker.*.totp": "TOTP secret",
    "tracker.lst.free": "Free (percent)",
    "watch_folder.enabled": "Put each torrent in a watch folder",
    "watch_folder.path": "Folder",
    **{
        f"{section}_parse_claim{key}": text
        for section in ("movie_management.mvr", "series_management.tvr")
        for key, text in (
            ("s", "Read claims from the file name"),
            ("_edition", "Edition and cut"),
            ("_frame_size", "Frame size (IMAX, Open Matte)"),
            ("_localization", "Subbed or dubbed"),
            ("_re_release", "PROPER or REPACK"),
            ("_remux", "REMUX"),
            ("_hybrid", "HYBRID"),
            ("_release_group", "Release group"),
        )
    },
    **{
        f"{section}_colon_replace_{key}": text
        for section in ("movie_management.mvr", "series_management.tvr")
        for key, text in (
            ("filename", "Colons in file names"),
            ("title", "Colons in titles"),
        )
    },
    "series_management.tvr_multi_episode_style": "Files with several episodes",
    **{
        f"series_management.tvr_{name}_{kind}_token": text
        for name in ("standard", "daily", "anime", "dvd")
        for kind, text in (("episode", "File name"), ("title", "Title"))
    },
    "movie_management.mvr_enabled": "Rename movies",
    "movie_management.mvr_token": "File name",
    "movie_management.mvr_title_token": "Title",
    "disc_management.rename_root_folder": "Rename the disc folder",
    "disc_management.bluray_name_token": "Blu-ray name",
    "disc_management.dvd_name_token": "DVD name",
    "series_management.tvr_enabled": "Rename series",
    "series_management.tvr_season_folder_token": "Season folder",
    "series_management.tvr_season_subfolder_token": "Season subfolder",
    "global_management.title_clean_rules": "Title clean-up rules",
    "screenshots.screenshots_enabled": "Take screenshots",
    "screenshots.screen_shot_count": "Screenshots to take",
    "screenshots.ss_mode": "Default mode",
    "screenshots.sub_size_height_720": "Subtitle size, up to 720p",
    "screenshots.sub_size_height_1080": "Subtitle size, up to 1080p",
    "screenshots.sub_size_height_2160": "Subtitle size, above 1080p",
    "screenshots.trim_start": "Skip at the start (%)",
    "screenshots.trim_end": "Skip at the end (%)",
    "screenshots.min_required_selected_screens": "Fewest to pick",
    "screenshots.max_required_selected_screens": "Most to pick",
    "screenshots.auto_accept_comparisons": "Accept synced comparisons",
    "screenshots.comparison_subtitles": "Label comparisons",
    "screenshots.comparison_subtitle_source_name": "Source label",
    "screenshots.comparison_subtitle_encode_name": "Encode label",
    "screenshots.optimize_generated_images": "Optimize generated images",
    "screenshots.optimize_dl_url_images": "Optimize opened images",
    "image_hosts.chevereto_v3": "Chevereto V3 sites",
    "image_hosts.chevereto_v4": "Chevereto V4 sites",
    "user_tokens.tokens": "User tokens",
    "plugins.wizard_page": "Input",
    "template_settings.block_syntax_color": "Blocks",
    "template_settings.variable_syntax_color": "Tokens",
    "template_settings.comment_syntax_color": "Comments",
    "template_settings.warning_syntax_color": "Unknown tokens",
    "template_settings.newline_sequence": "Line ending",
    "template_settings.trim_blocks": "Trim blocks",
    "template_settings.lstrip_blocks": "Strip space before blocks",
}

HELP: Mapping[str, str] = {
    "general.releasers_name": "As shown in NFOs.",
    "general.release_group": (
        "Your group tag, printed by {release_group} in file names, titles and "
        "NFOs. Blank: taken from the input's file name."
    ),
    "general.tmdb_language": "For titles, plots and the rest of TMDB's answers.",
    "general.media_search_mode": "Leaves out what is not chosen.",
    "general.working_dir": "Torrents, images and saved jobs go here, a folder each.",
    "general.review_uploads": (
        "Off, a release you start here uploads by itself once it is worked out, "
        "unless it may be a dupe or something needs you. A preset can say otherwise."
    ),
    "general.release_folder": (
        "While the web UI runs, each release that appears here becomes a draft "
        "once it is copied in full. It always waits for you, whatever the setting "
        "above says. What is there already is left alone."
    ),
    "general.release_folder_preset": (
        "What those drafts are filled in from. With none, they go to the trackers "
        "ticked for new uploads."
    ),
    "general.webhook_url": (
        "Told when a release waits for review, needs an answer, was uploaded or "
        "failed. A Discord webhook, or any address that takes JSON."
    ),
    "torrent_client.*.specific_params.check_seeding": (
        "After an upload, waits until qBittorrent has checked the files, at most two "
        "minutes, and says when a torrent is not seeding."
    ),
    "torrent_client.qbittorrent.host": (
        "Its Web UI's address, e.g. http://127.0.0.1. To reach another machine use "
        "https, or your password crosses the network unencrypted."
    ),
    "torrent_client.qbittorrent.port": "Of the Web UI. 0 when the address has it.",
    "torrent_client.qbittorrent.specific_params.auth_mode": (
        "qBittorrent takes one or the other, never both. An API key needs "
        "qBittorrent 5.2.0 or newer."
    ),
    "torrent_client.qbittorrent.specific_params.api_key": (
        "Found in qBittorrent under Options > Web UI > API key."
    ),
    "torrent_client.qbittorrent.specific_params.save_path_mode": (
        "Who says where the files are: qBittorrent (its own or the category's "
        "folder), the place the release is in, or the template below."
    ),
    "torrent_client.qbittorrent.specific_params.save_path_template": (
        "The whole folder as qBittorrent sees it, with file name tokens and your "
        "own. E.g. /media/movies/{title_exact} {release_year_parentheses}, or "
        "/media/movies/{title|initial} for folders from A to Z. Files are not "
        "moved there."
    ),
    "torrent_client.deluge.host": (
        "Its Web UI's address with the port, e.g. http://127.0.0.1:8112. To reach "
        "another machine use https, or your password crosses the network unencrypted."
    ),
    **{
        f"torrent_client.{client}.host": (
            f"Its address with the login in it, e.g. {example}. To reach another "
            "machine use https, or the login crosses the network unencrypted."
        )
        for client, example in (
            (
                "rtorrent",
                "https://user:password@example.com/plugins/httprpc/action.php",
            ),
            ("transmission", "http://user:password@127.0.0.1:9091/transmission/rpc"),
        )
    },
    "torrent_client.*.specific_params.label": "Given to each torrent. Blank for none.",
    "torrent_client.*.specific_params.path": (
        "The folder the files are in, as the client sees it. Blank uses its own."
    ),
    "torrent_client.rtorrent.specific_params.verify_tls": (
        "Leave this on unless the server has a certificate of its own making."
    ),
    "torrent_client.rtorrent.specific_params.ca_bundle": (
        "A file with the certificates to trust, for a server with a private one. "
        "Blank uses the system's."
    ),
    "tracker.*.upload_enabled": (
        "Off makes the torrent and the NFO, but does not upload or add it to your "
        "torrent client."
    ),
    "tracker.*.totp": (
        "Optional. Without it you are asked for the code when your account uses 2FA."
    ),
    "tracker.hdb.session_cookie": (
        "HDBits has no login for programs. Log in with your browser, open its "
        "developer tools (F12), and copy the Cookie request header of a page from "
        "the Network tab: name=value; name2=value2. When uploads fail with a "
        "session error, it has expired: paste a new one."
    ),
    "tracker.speedapp.api_token": (
        "Make one at https://speedapp.io/profile/api-tokens, with the "
        "torrent.upload and torrent.download permissions."
    ),
    "tracker.anthelion.api_key": (
        "Make one in your user settings on the site, with the Search, Upload and "
        "Download uses. Your account needs two-factor authentication."
    ),
    "tracker.anthelion.announce_url": "Shown at the top of the site's upload page.",
    "tracker.anthelion.source": (
        "Leave it at ANT. With another one the site changes the torrent, which is "
        "then downloaded again after the upload."
    ),
    "general.link_folder": (
        "Your files stay as they are, and the release is seeded under its new "
        "names from hard links here, which take no space. The folder has to be on "
        "the same drive or share. Blank renames the files themselves."
    ),
    "general.send_folder": (
        "For a torrent client on another machine: a share or folder the release "
        "is copied to before it is uploaded, as this machine sees it. Takes file "
        "name tokens, e.g. /mnt/nas/movies/{title|initial}. For a seedbox, a remote "
        "set up in rclone: seedbox:movies/{title|initial}. What you sent there "
        "yourself is used, and renamed if it has its old name. Blank sends nothing."
    ),
    "general.check_for_updates": "Asks GitHub at most twice a day, and your plugin repositories once a day.",
    "general.check_scene": (
        "Says on the release page when a file has a scene release's name. "
        "Sends that name to srrdb.com, and to ngp.re when srrDB does not have it. "
        "Anthelion is told about it too."
    ),
    "tracker.*.banned_groups": (
        "A release by one of these is left out for this tracker until you tick "
        "it. Copy them from the tracker's rules: none come with NfoForge. "
        "* stands for any text."
    ),
    **{
        f"tracker.{key}.announce_url": (
            "Optional. The tracker puts its own in the torrent, which is "
            "downloaded again after the upload."
        )
        for key, tracker in TRACKER_TABLES.items()
        # SpeedApp has no such setting
        if tracker in RETURNS_ITS_TORRENT and tracker is not TrackerSelection.SPEEDAPP
    },
    "general.enable_plugins": "Off keeps the picks, but loads no plugin.",
    "dependencies.ffmpeg": "Makes the screenshots. Found by itself when it is on the "
    "PATH.",
    "dependencies.ffprobe": "Found by itself when it is beside FFmpeg.",
    "dependencies.rclone": "Only for sending releases to a remote of its. Found by "
    "itself when it is on the PATH.",
    "dependencies.enable_mkbrr": "Falls back to the built-in maker if it fails.",
    "watch_folder.enabled": "For a torrent client that adds what appears there by itself.",
    "libraries.instances": "Asked what a release is before TMDB is searched.",
    "enc0re.instances": "Asked who has claimed a release before it is uploaded.",
    "api_keys.tmdb_api_key": "Optional. Blank uses the key that comes with NfoForge.",
    "image_hosts.chevereto_v3": "Chevereto V3 logs in with a user name and password.",
    "image_hosts.chevereto_v4": "Chevereto V4 uploads with an API key.",
    "tracker.settings.tracker_order": "Uploads go to them in this order.",
    "disc_management.rename_root_folder": (
        "Or its .iso. Files inside a disc are never renamed."
    ),
    "disc_management.bluray_name_token": (
        "E.g. Movie 2020 1080p GBR Blu-ray AVC DTS-HD MA 5.1-Group"
    ),
    "disc_management.dvd_name_token": "E.g. Movie 2020 PAL DVD9 AC3 5.1-Group",
    "movie_management.mvr_enabled": "Off keeps the file's own name.",
    "series_management.tvr_enabled": "Off keeps the files' own names.",
    "movie_management.mvr_parse_claims": (
        "Read from the file name what MediaInfo cannot verify. Quality, source "
        "and streaming service are always read."
    ),
    "series_management.tvr_parse_claims": (
        "Read from the file name what MediaInfo cannot verify. Quality, source "
        "and streaming service are always read."
    ),
    "series_management.tvr_season_folder_token": (
        "Only when a folder is opened. Several seasons give a range, e.g. S01-S05."
    ),
    "series_management.tvr_season_subfolder_token": (
        "For a pack with a folder per season. Blank uses the season folder's."
    ),
    "screenshots.screen_shot_count": "How many there are to pick from.",
    "screenshots.trim_start": "At most 30.",
    "screenshots.trim_end": "At most 30.",
    "screenshots.auto_accept_comparisons": (
        "With FrameForge: use the pairs without a pick once it confirms the sync."
    ),
    "screenshots.optimize_dl_url_images": "Turned into PNG before uploading again.",
    "template_settings.trim_blocks": "Drop the first line break after a block.",
    "template_settings.keep_trailing_newline": "Keep the template's last line break.",
}

# paths on the server, and what may be picked for each
PATHS: Mapping[str, str] = {
    "general.working_dir": "folder",
    "general.release_folder": "folder",
    "general.link_folder": "folder",
    "watch_folder.path": "folder",
    "dependencies.ffmpeg": "file",
    "dependencies.ffprobe": "file",
    "dependencies.frame_forge": "file",
    "dependencies.mkbrr": "file",
    "dependencies.bdinfo": "file",
    "dependencies.dovi_tool": "file",
    "dependencies.hdr10plus_tool": "file",
    "dependencies.rclone": "file",
}

# `mvr_` and `tvr_` name the section a setting is already shown in
_PREFIXES = ("mvr_", "tvr_")


def text_for(texts: Mapping[str, str], path: str) -> str | None:
    """`path`'s entry, by its own name or with one table name as `*`."""
    if path in texts:
        return texts[path]
    parts = path.split(".")
    for index in range(1, len(parts)):
        if (
            found := texts.get(".".join([*parts[:index], "*", *parts[index + 1 :]]))
        ) is not None:
            return found
    return None


def short_key(key: str) -> str:
    """The key without what its section says, for making a label of."""
    for prefix in _PREFIXES:
        key = key.removeprefix(prefix)
    if key.startswith("parse_claim_"):
        return "read_" + key.removeprefix("parse_claim_")
    return key.removesuffix("_token") if key.endswith("_title_token") else key
