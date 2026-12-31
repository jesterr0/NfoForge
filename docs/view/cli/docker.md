# Docker

NfoForge comes as a container image for servers, such as Unraid, a seedbox or a NAS. It serves the [web UI](#the-web-ui), and runs the [command line](command-line.md) when you give it a command. The image has everything a run needs:

| Tool | Used for |
| --- | --- |
| FFmpeg, FFprobe | Screenshots, and reading video for FrameForge |
| FrameForge 3 | Advanced comparisons |
| bdinfo-rs | BDInfo reports for full Blu-ray discs |
| mkbrr | Building torrents |
| dovi_tool, hdr10plus_tool | [HDR graphs](../web-ui/web-ui.md#audio-and-hdr-graphs-in-the-nfo) in NFOs |
| rclone | [Sending releases to a seedbox](#sending-to-a-seedbox) |
| Textual | The [full-screen interface](command-line.md#the-full-screen-interface) |

The image is built for `linux/amd64`.

## Running It

```bash
docker run --rm -it \
  -v /mnt/user/appdata/nfoforge:/config \
  -v /mnt/user/data:/data \
  -p 8765:8765 \
  ghcr.io/jesterr0/nfoforge:latest \
  upload "/data/movies/The.Movie.2024.1080p.BluRay.x264-GRP.mkv" --trackers TL
```

Everything after the image name is an `nfoforge` command: `upload ...` runs `nfoforge upload ...`. A program's name runs that program instead, e.g. `frameforge --help` or `sh`. With no command, the container serves the [web UI](#the-web-ui).

Keep `-it` so the run can ask its questions. Without a terminal, nobody is there to answer them, and a run that needs an answer stops (see [Questions](command-line.md#questions)).

## The Web UI

```bash
docker run -d --name nfoforge \
  -v /mnt/user/appdata/nfoforge:/config \
  -v /mnt/user/data:/data \
  -p 8766:8766 \
  ghcr.io/jesterr0/nfoforge:latest
```

Open `http://SERVER:8766`, with SERVER being your server's address. The web UI is new. The first time, the page offers to set NfoForge up, so the commands under [First Run](#first-run) are not needed for it. The [Web UI](../web-ui/web-ui.md) page says what it does. Its file browser shows the container's folders: the release is picked from where you mounted it, e.g. `/data`.

Open it by address, or name the host in `NFOFORGE_ALLOW_HOST` (e.g. `tower.local`): a host name the server does not know is refused, which keeps other web pages from reaching it through your browser.

There is no login until you set one on the page. Until then, anyone who can reach the port can use NfoForge, so keep the port on your own network. **Only away from home** skips the login for this machine and the local network; **Always** asks everyone. Plain HTTP sends the password as it is: to reach NfoForge from outside, put it behind a proxy with HTTPS (and put its address in `NFOFORGE_ALLOW_ORIGIN` if the proxy rewrites the host). Deleting `/config/auth.json` while the container is stopped turns the login off.

## First Run

```bash
docker run --rm -it -v /mnt/user/appdata/nfoforge:/config ghcr.io/jesterr0/nfoforge setup --no-import
docker run --rm -it -v /mnt/user/appdata/nfoforge:/config ghcr.io/jesterr0/nfoforge config edit
docker run --rm -it -v /mnt/user/appdata/nfoforge:/config ghcr.io/jesterr0/nfoforge config check
```

`setup` creates the profile, `config edit` opens it in nano, and `config check` reports what is still missing. To bring over a profile from another machine instead, copy your data folder into `/config` and run `setup`, which upgrades it.

The tool paths are filled in for you: setup finds the image's FFmpeg, FFprobe, FrameForge, bdinfo-rs, mkbrr, dovi_tool, hdr10plus_tool and rclone in `/usr/local/bin`. A profile copied from Windows still points at `.exe` paths. Clear those (`ffmpeg = ""`) and the next run finds the image's tools.

## Folders

| Path | Holds |
| --- | --- |
| `/config` | The data folder: profiles, credentials, templates, plugins, saved jobs, logs, and rclone's configuration. Mount it, or everything is lost when the container is removed |
| `/data` | Your media. It is also the working directory, so relative paths start here |

Plugins go in `/config/plugins`, the same as the data folder's `plugins` folder elsewhere. The page installs them from a [plugin repository](../plugins/repositories.md) or a ZIP once a login is set. To use your own build of a tool, put it under `/config` and set its path in the profile's `[dependencies]`.

If NfoForge hands torrents to a client running in another container, mount the media at the same path in both, so the save path NfoForge sends is one the client can find.

## Sending to a Seedbox

The image has rclone, which NfoForge [sends releases to a seedbox](../getting-started/seeding-elsewhere.md#a-seedbox) with. Add your seedbox to it once, in the running container and as your `PUID:PGID`:

```bash
docker exec -it -u 99:100 nfoforge rclone config
docker exec -it -u 99:100 nfoforge rclone lsd seedbox:
```

The [questions it asks](../getting-started/seeding-elsewhere.md#2-add-your-seedbox-to-rclone) are the same as elsewhere. Its configuration is in `/config/rclone/rclone.conf`, so it stays when the container is updated. It has your seedbox's login: treat a backup of `/config` accordingly.

- Unraid's **Console** button runs as root, and so would own the file that `rclone config` writes. Use the command above, or restart the container afterwards: NfoForge then takes the file over.
- A configuration you have already can be copied to `/config/rclone/rclone.conf`.
- An SSH key goes in `/config/rclone` too. Give its path in the container as the remote's `key_file`.
- To limit its speed, add `-e RCLONE_BWLIMIT=5M` to the container.

## Settings

| Variable | Default | What it does |
| --- | --- | --- |
| `PUID`, `PGID` | `99`, `100` | The user and group NfoForge runs as, and so the owner of what it writes. `99:100` is Unraid's `nobody:users`; on other systems use your own (`id -u`, `id -g`) |
| `UMASK` | `022` | Permissions of new files |
| `NFOFORGE_HOST` | `0.0.0.0` | The address the web UI is served on |
| `NFOFORGE_PORT` | `8766` | The web UI's port |
| `NFOFORGE_ALLOW_HOST` |  | Host names the web UI may be opened by, comma-separated. An address needs no entry |
| `NFOFORGE_ALLOW_ORIGIN` |  | A proxy's address, when it rewrites the host, e.g. `https://nfoforge.example.com`. Comma-separated |
| `NFOFORGE_REVIEW_HOST` | `0.0.0.0` | The address the screenshot review page is served on |
| `NFOFORGE_REVIEW_PORT` | `8765` | The screenshot review page's port |
| `RCLONE_CONFIG` | `/config/rclone/rclone.conf` | rclone's configuration. Its other options have variables too, such as `RCLONE_BWLIMIT` |
| `NFOFORGE_CONFIG` |  | The profile the command line uses, as `--config` does |

The [other variables](command-line.md#environment-variables) work here too.

When started as root, NfoForge prepares `/config` for `PUID`/`PGID` and fixes ownership on existing NfoForge state where needed. It keeps existing permission modes. Running with `--user UID:GID` uses that identity and skips ownership repair.

Mount `/config` read-write. If startup reports an access error, check the host appdata folder's permissions for the UID and GID in the message.

## Reviewing Screenshots

With `--review-screenshots`, the review page is served on port 8765 while the question is open. Publish the port (`-p 8765:8765`) and open `http://SERVER:8765/review.html`, with SERVER being your server's address. The run prints the page's URL with `localhost`; put the server's address in its place. If port 8765 is already in use, the page cannot be served. Publish a different port, e.g. `-p 9000:9000`, and pass `--review-port 9000` or set `NFOFORGE_REVIEW_PORT`.

The page is served to anyone who can reach the published port. On a server open to the internet, publish it only to the machine itself (`-p 127.0.0.1:8765:8765`) and reach it through an SSH tunnel.

## Compose

`docker/compose.yaml` in the repository holds the settings above. `docker compose up -d` serves the web UI and publishes the review page's port. Run the command line inside the same container, as your `PUID:PGID` (`exec` skips the step that switches user):

```bash
docker compose exec -u 99:100 nfoforge nfoforge setup --no-import
docker compose exec -u 99:100 nfoforge nfoforge upload /data/Movie.2024.1080p.BluRay.x264-GRP.mkv --trackers TL
```

## Building It Yourself

```bash
git clone https://github.com/jesterr0/NfoForge.git
cd NfoForge
docker build -t nfoforge .
```

The tools' versions are build arguments at the top of the `Dockerfile` (`FRAMEFORGE_VERSION`, `BDINFO_VERSION`, `MKBRR_VERSION`, `DOVI_TOOL_VERSION`, `HDR10PLUS_TOOL_VERSION`, `RCLONE_VERSION`, `FFMPEG_IMAGE`), each with the SHA-256 its download is checked against.
