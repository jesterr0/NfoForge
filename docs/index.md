# NfoForge

A powerful media upload assistant, in your [browser](view/web-ui/web-ui.md) or from the [command line](view/cli/command-line.md).

## Information

NfoForge is currently under active development, and I’m excited to share it with the community now that it has reached a stable stage.

Movies are supported, and series support is now available for standard TV episodes, daily/date releases, anime/absolute-numbered releases, and episode packs. Some tracker-specific series paths are still limited; see [Series Support](view/getting-started/series-support.md).

## Key Features

- Token system for advanced media file renaming.
- TMDB title metadata, with TVDB and AniList/MAL enrichment where applicable.
- Optional external metadata-transformer plugins with automatic TMDB fallback.
- Flexible Jinja-based template system for NFO file generation.
- Screenshot generation and upload, including comparisons.
- Output file organization, saving .torrent and NFO files to disk.
- Torrent cloning support for multi-tracker releases without re-generation.
- Duplicate release checker - checks trackers for duplicates pre-upload.
- Integration with Deluge, qBittorrent, Transmission, rTorrent, and watch folders, as well as fast resume support.
- Sends releases to the machine that seeds them: [a NAS or a seedbox](view/getting-started/seeding-elsewhere.md).
- Plugin support for Python (.py) and compiled (.pyd) files (.pyd compiled files require the same Python version as NfoForge).
- Support for movie files in MKV and MP4 format.
- Series matching, renaming, NFO generation, and supported tracker uploads.
- Light and dark mode.
- Additional format support and features coming soon!

## Supported Trackers

- BeyondHD
- TorrentLeech
- PassThePopcorn
- ReelFliX
- Aither
- HUNO
- LST
- DarkPeers
- ShareIsland
- OnlyEncodes
- UploadCX
- HDBits
- Blutopia
- SeedPool
- UTP
- Yu-Scene
- FearNoPeer
- SpeedApp (personal API token with `torrent.upload` and `torrent.download`)
- Anthelion (movies; API key with the Search, Upload and Download uses)

<!-- prettier-ignore -->
!!! info
    Supported trackers will be added over time. If you'd like a tracker added, open an [issue](https://github.com/jesterr0/NfoForge/issues/new) and it will be considered. *Pull requests are also welcome if you have the ability.*

## Supported Operating Systems

- Windows 8.1+
- Linux (tested on Ubuntu 24.04.1 LTS)
- MacOs _(untested)_

## Supported Image Hosts

- Chevereto v3/v4 -- add as many sites as you like, each with a label of your choosing. Any site running Chevereto works, including [ptscreens.com](https://ptscreens.com/), which is offered as a preset.
- ImageBox
- ImageBB
- OnlyImage
- Pixhost
- Lensdump

## Requirements

- FFMPEG and/or [FrameForge **3.0+**](https://github.com/jessielw/FrameForge/) depending on your preferred image generation type. FrameForge needs only FFmpeg and FFprobe (set in Settings → Tools). Older FrameForge versions are no longer supported.

## Support

If you have questions, need support, or want a new feature, please open an issue on [GitHub](https://github.com/jesterr0/NfoForge).

## Attribution

![TMDB](images/misc/tmdb_med.png){ width=100%, style="max-width: 64px;" }  
Metadata provided by [TMDB](https://www.themoviedb.org/).

![TVDB](images/misc/tvdb.png){ width=100%, style="max-width: 64px; background-color: #ffffff47; border-radius: 5px; padding: 3px;" }  
Metadata provided by [TVDB](https://www.thetvdb.com/). Please consider adding missing information or [subscribing](https://thetvdb.com/subscribe).

## Donations

NfoForge is a free application. Donations of any size are greatly appreciated and will support NfoForge's active development. Thank you!

#### Bitcoin

<img src="https://github.com/user-attachments/assets/88b7643f-8567-4d6d-ade4-13d725490062" alt="bitcoin:bc1qwkhxfea0zmnuatt9fe784q87w0mwl72wd24xxc" width="140"><br /> BTC: `bc1qwkhxfea0zmnuatt9fe784q87w0mwl72wd24xxc`

#### Ethereum

<img src="https://github.com/user-attachments/assets/e34fa9d4-531f-4586-9deb-47413861279a" alt="ethereum:0x86a726C7158b852C8001Fb6762f3a263742529e6" width="140"><br /> ETH: `0x86a726C7158b852C8001Fb6762f3a263742529e6`
