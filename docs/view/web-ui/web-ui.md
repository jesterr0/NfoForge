# Web UI

NfoForge in a browser: start releases, look over exactly what each tracker will get, and upload. It takes the place of the desktop app, and uses the same settings and saved releases.

![A release's page, ready to upload](../../images/web-ui/release.png)

## Start It

| You have | Do this |
| --- | --- |
| Windows | [Download the web UI](#windows) and run **NfoForge.exe** |
| Linux or macOS | [Download the web UI](#linux-and-macos) and run `./nfoforge` |
| A server or NAS with Docker | [Run the image](../cli/docker.md#the-web-ui) and open `http://SERVER:8766` |
| A source checkout | [`nfoforge serve --open`](../cli/command-line.md#the-web-ui) |

### Windows

1. Download `NfoForge-Web-<version>-windows.zip` from the [releases](https://github.com/jesterr0/NfoForge/releases) and extract it to a folder of your own.
2. Get FFmpeg if you do not have it: run `winget install Gyan.FFmpeg` in a terminal. It makes the screenshots.
3. Run **NfoForge.exe**. It adds an icon to the tray and opens the page in your browser.

NfoForge finds FFmpeg by itself when it is on the `PATH`. Otherwise give the path of `ffmpeg.exe` under **Settings > Tools**; `ffprobe.exe` is found beside it. Everything else is in the folder: Python, FrameForge, bdinfo-rs, mkbrr, dovi_tool, hdr10plus_tool and rclone. Your settings are kept in [the same place](../getting-started/install.md#where-your-settings-are-kept); a folder named `data` beside **NfoForge.exe** keeps them there instead.

To update, quit NfoForge, extract the new version into a new folder and move your `data` folder over if you made one.

`nfoforge.cmd` in the folder is the [command line](../cli/command-line.md): `.\nfoforge.cmd --help`.

### Linux and macOS

The downloads are for 64-bit Intel and AMD on Linux, and for Apple silicon on macOS.

1. Download `NfoForge-Web-<version>-linux.tar.gz` or `NfoForge-Web-<version>-macos.tar.gz` from the [releases](https://github.com/jesterr0/NfoForge/releases) and extract it: `tar xzf NfoForge-Web-*.tar.gz`.
2. Get FFmpeg if you do not have it, from your system's packages or with `brew install ffmpeg`.
3. In the `NfoForge-Web` folder, run `./nfoforge`. It opens the page in your browser, and runs until you press `Ctrl+C`.

The folder holds the same as [the Windows one](#windows), and settings are kept in the same way. With something after it, `nfoforge` is the [command line](../cli/command-line.md): `./nfoforge --help`. On a machine with no browser, run `./nfoforge serve`. There is no tray icon, and a new version is not installed from the page: extract it into a new folder, and move your `data` folder over if you made one.

- **macOS refuses to open it:** the download is not signed. Run `xattr -dr com.apple.quarantine NfoForge-Web` once.
- **Linux cannot read media files:** MediaInfo needs the `libpsl` library, which nearly every desktop has but a small server may not. Install `libpsl5t64` on Debian 13 or Ubuntu 24.04 and newer, `libpsl5` on older ones, or `libpsl` on Fedora and Arch.

## First Start

The first time, the page offers to set NfoForge up. That makes your first profile, or brings your settings over from an older NfoForge's folder. Then:

1. **Settings → Trackers:** fill in the credentials of the trackers you upload to.
2. **Settings → Templates:** make a template with **New template**, and tick the trackers that use it. A tracker without one uploads with no NFO.
3. **Settings → Image hosts:** set one up if you upload screenshots.
4. **Settings → Check** says what is still missing.

After an update that changes how profiles are kept, the page asks to bring them up to date first. A copy of each is kept in `old_configs`; an older NfoForge cannot open them after that.

## Upload a Release

![The Upload page](../../images/web-ui/upload.png)

1. On **Upload**, pick the release and press **Start**. It opens on [a page of its own](#the-release-page).
2. Answer what it asks, at the top of that page.
3. Look at the names and screenshots under **Presentation**, and at each tracker's title and NFO under **Trackers**.
4. Press **Upload to … trackers**. It opens [a last check](#check-before-upload) of what each tracker gets.
5. Press **Upload to … trackers** there.

Nothing is sent and no file is renamed before that last step.

## The Pages

The page has four parts, with a picker for the profile when there are several:

- **Upload** starts a release: pick it from the server's folders (or paste its path), a preset and the trackers. **Start** opens it on [a page of its own](#the-release-page). Several can be started at once with the same preset and trackers: tick them in the browser, or **Add another** path. Each gets its own page, listed on Releases, and one that can't start is named without holding up the others. To upload by hand, tick **Only make the files** at a tracker on the release's page, for that release only, or turn **Upload to this tracker** off in Settings for all of them: the release's torrent and NFO are made for that tracker, and the page shows the folder they are in. Under **Files** they can be downloaded, one by one or all in a ZIP, and the title, NFO and MediaInfo copied into the tracker's upload form. A finished release keeps them on its page until its working files are cleaned up; the NFOs and MediaInfo stay. A torrent has your passkey in it, so do not share it. Press **I uploaded it** once you have: the release then counts as uploaded to that tracker and is not sent there again. **Undo** takes that back. Its screenshots still go to your image host, for the links in the NFO. The trackers you start with are ticked again next time, in Settings too, unless they came with a preset. When a plugin reads the release, its options (`--plugin-opt`) are offered too. A saved job that is carried on shows its stages, progress and log here, and its questions are asked on the page, [the review](../cli/command-line.md#reviewing-an-upload) among them. **Stop and save the job** at a question saves it. An upload or image host that fails [is asked about](../cli/command-line.md#when-an-upload-fails) here too.
- **Releases** lists the run going on and the saved jobs, to filter by state or find by name or tracker. Several can be [deleted at once](#several-releases-at-once). A draft opens on its release page. **Upload** on a draft opens [the last check](#check-before-upload), and sends it once you confirm. **Upload approved** sends [the approved ones](#approving-releases). Opening one that has a question answers it and carries it on (`jobs answer`, `jobs resume`).
- **Presets** makes, changes and deletes [presets](../cli/command-line.md#presets). A release's page can also be saved as one, without what fits that release alone. Picking a preset with trackers on Upload ticks them.
- **Settings** edits the profile, a section at a time (or find a setting by name). It also holds the profile's check and where its files are (`config check`, `config path`), whether each tracker is set up, the plugins that loaded or why one did not, and the page's login.

One run goes at a time, in the server: closing the tab leaves it waiting at its question until the page is opened again. The side menu shows it from every page, and the browser tab's title follows its progress. More releases can be started meanwhile; they are worked out once it is done. **Upload** on one that is ready already has it wait for its turn: it then goes out by itself, as [the approved ones](#approving-releases) do.

Press `?` for the keyboard shortcuts. On a release's page, `A` opens the check to approve it, `Ctrl+Enter` the one to upload it, and `N` goes to the next release that waits. **Help** in the side menu opens these pages.

In Settings, Save writes only what changed, keeps the previous file in `old_configs`, and refuses a change that would stop the profile loading, saying why. Changes not saved yet are kept in the browser, also when the tab is closed or reloaded, except for passwords and keys, which have to be typed again. **Appearance** has the page's theme, colors, size and corners. They are saved in the profile as you pick, so every browser shows them. If `config edit` saved the file since the page read it, Save refuses and asks for a reload, which keeps your changes. Credentials are never shown, only whether each is filled in; type a new one to replace it. A profile that does not load opens there too, to be fixed. Plugins are installed, updated and removed there too, from a ZIP or a [plugin repository](../plugins/repositories.md).

Some sections do more than list settings:

- **Trackers** are split into yours and those not set up. Their upload order is dragged into place, or moved with the arrow buttons.
- **Movies** and **Series** show what each name comes out as while you change it, made from an example release. **Naming rules** does the same for the title clean-up rules, on a title you type.
- **Image hosts** also holds your Chevereto sites: V4 sites take an API key, V3 sites a login.
- **Templates** edits the NFO templates themselves: their text with its tokens and blocks in color, a list of tokens to insert, a preview filled in from an example or from one of your drafts, and which trackers use each. A draft's preview is the NFO its tracker would get, with stand-ins for screenshots not uploaded yet; it goes by the saved settings. **Rename** changes the name in every profile and draft that uses the template. A template is saved with its own button, as every profile shares it. A deleted one is moved to `deleted` inside the templates folder.
- **User tokens** are your own `usr_` tokens, for names or for NFOs. Each can say what it is for, which is shown wherever tokens are listed.

![The template editor, with the tokens to insert beside it](../../images/web-ui/templates.png)

Templates run in Jinja's sandbox: a template can use its tokens, filters and blocks, but cannot reach into Python.

## The Release Page

A release started on the Upload page gets a page of its own, in three sections: **Release** (is it the right thing), **Presentation** (does it look right) and **Trackers** (where does it go). Nothing has to be done in order.

The box at the top says what is being worked out. Questions and problems come up in that same box, with what it takes to settle them: the title search when TMDB has no match, or the files that have no episode. It goes away once the release is ready. Scrolled down, press **1 question needs you** in the pinned bar to get back to it. When you change something later, a thin line in that bar shows it is being worked out, and only what is made again is dimmed.

The bar at the top stays in view, with the main buttons and a link to each section. A section with something odd in it says so there, such as **11 to check**: press it to go to what it is about. It holds nothing up, so look and then upload. On a phone, **Approve** and **Upload** are at the bottom. **More** has the audio check, saving as a preset and deleting the draft, and **Next release** goes on to the next one that waits.

What you rarely change is folded to one line with what it holds now, and says **set by you** if you changed it.

### Release

- **The title** is what TMDB found. When several titles have the same name and year, the page asks which one it is, with each one's poster, plot, original title and page. **Not this one** searches again, by title or by a TMDB or IMDb link, and shows how long each movie runs so you can compare it with the file, and **Edit IDs** has the TMDB, IMDb, TVDB and MyAnimeList IDs that are sent, to correct or fill in. A missing IMDb ID (or TVDB ID, for a series) is something to check, with a link to look for it; you can upload without. When TMDB has the IMDb ID you give on another title, the page asks whether to switch to that one or to keep yours with that ID. **Title to use** offers the other titles TMDB has for it, **Year to use** takes another year than TMDB's, such as the one in the file name. When a film's file name has another year than TMDB, that is something to check too, and TMDB's is used until you choose, and a Blu-ray with several playlists can be switched to another one. What TMDB, TVDB and AniList answer is kept for an hour; **Refresh metadata** asks them again, for when something was just added or corrected there.
- **Episodes**, for a series, says which episode each file is. Change a season, its episodes (`1-2` or `1,3` for a file with several) or a title in the list; the arrow takes a file back to how it was matched. Above the list, a season is set for all the files in it at once; with a **First episode** they are also numbered from there, in the order listed. **Numbered in** picks which of TVDB's orderings the files follow, with how well each fits them, and **Named as** the pattern their names use. **Match by episode title** says how alike a file's name and an episode's title have to be when the name has no episode numbers, or turns that off. A file with no episode, two files on the same one, and a file name with another episode's title are pointed out. So are a special or another season's file in a pack, and episodes missing from the middle of a season, though a pack can be right as it is. **Look an episode up on TVDB** searches the show's episodes. Choosing another match clears what was changed here.

### Presentation

![Names and screenshots under Presentation](../../images/web-ui/presentation.png)

- **Tokens for this release**, under the names, sets what a token says in this release's names and titles whatever its files say, and can use another file name template. Both are for this release only; a preset can hold them for many.
- **Names** has the new file names, with the present ones under them. **Change the names** has the values they are made of. Each says where it came from (the file name, the profile, or you), and one you set can go back to what was found. For a pack these are the folder's and the title's; under **Each episode**, every file has its own edition, repack, service and so on, set one at a time or for all. A movie whose length does not fit TMDB's is pointed out: much longer often means a longer cut whose edition is not set. TMDB lists one length, so it cannot say which cut it is. With **Look scene releases up on srrDB and NGP.re** on in Settings, so is a file with a scene release's name.
- **Screenshots** shows the picked ones. Pick others, make new ones or another number of them, compare with the source, or use none. **Where they come from** also takes your own: a folder of images on the server, or the links an image host gave you, which are used as they are. For a comparison, the page says how the source is cropped when it differs in size from the encode, and lets you set the crop yourself and move the source by some frames when the two are out of step.
- **Notes** holds the release notes, which can be kept under a name and used again, the encode logs (the `encode_logs` token), and whatever the NFO templates ask for. A release that VideoForge made fills its encode log in by itself, also when its video was reused from an earlier VideoForge encode: NfoForge looks for the job record in the `_tmp` folders beside the file, its folder and its source, and in VideoForge's own data on the same computer. For any other, **Take it from a log** reads x264 or x265's closing statistics from a StaxRip, FFmpeg or encoder log. A film that TMDB lists no genres for is asked about here when it goes to Anthelion, which needs some.

### Trackers

![A tracker's title, image host and NFO](../../images/web-ui/trackers.png)

- **Each tracker** has a tick, its title, and the possible dupes. **NFO and options** under it says what it gets and opens the rest; open as many as you like to compare. With only one tracker, it is open already. One that does not take this kind of release, such as a series or a full disc, is left out and says why, and stays picked for your next release. Take one off with its cross, or add another below. That works from the start, while the files are still read.
- **Its image host and NFO template** are for this release only, but the host you pick is used again for that tracker's next release. A tracker that has used none yet gets the profile's image host when there is just one; with several, the page asks you to pick. A tracker that may already have the release is left out until you tick **Upload to … anyway**. So is one whose list of groups it does not take has this release's group; fill that list in under the tracker in Settings. Ticks are remembered in this browser until the duplicate check finds something else.
- **Request it fills**, on trackers whose uploads can say so (Anthelion), takes the number of a request on the site or its page's address. The upload's log says whether it was filled.
- **What the upload says of itself**, such as live or draft, promo, anonymous and internal, is under **NFO and options** too, with whatever the tracker offers. It starts as Settings has it and is changed for this release only. One you changed says so, with what Settings has.
- **Its NFO** can be edited. If the release changes after that, the page says so and lets you keep yours or take the new one.
- **Upload options** turns the search for dupes and adding to your torrent client off for this release. With qBittorrent in use, the folder it finds the release in can be changed here too.

Every change is saved at once, and only the parts that depend on it are worked out again, so a release can be left and opened later from **Releases**. Nothing is sent and no file is renamed until you confirm [the last check](#check-before-upload). With **Review each upload before it goes out** turned off in Settings (General), or `review = false` in the preset, a release uploads by itself once it is ready. It still waits when something needs you, when a tracker may already have it, or once you change anything on its page. The page then shows how each tracker goes, with a failure's question on its tracker, and in the end the title each one got. The log is under it: it follows the newest line until you scroll up, **Latest** goes back there and **Copy** takes all of it. **Stop the upload** finishes the tracker it is at and leaves the rest. An upload that fails before it reaches a tracker leaves the release as it was, to change and upload again. **Give the files their old names back** undoes the rename.

## Updating

When a newer NfoForge is out, the side menu and the tray icon's menu say so. Click it to read what is new.

The Windows release with the tray icon installs it for you: press **Install and restart**. It downloads the release, compares it with GitHub's checksum and starts it once to see that it runs. Then NfoForge closes, swaps the program's folders and starts again, and the open page comes back by itself. An upload in progress is finished first.

- Your data folder is not touched, nor is anything of yours in the NfoForge folder, such as `data` or your own programs in `tools`.
- If a file is in use, for example by a command line still running from that folder, the version you had is put back and the page says so.
- From another device, set a login first (**Settings > Login**).

Everything else shows the new version only. Update Docker with `docker pull`, a source checkout with `git pull`, and [Linux and macOS](#linux-and-macos) with the new download.

The side menu also says when a plugin has an update; see [Plugin Repositories](../plugins/repositories.md).

NfoForge asks GitHub at most twice a day, and your plugin repositories once a day. **Look for new versions** in Settings turns both off.

## Where qBittorrent Finds the Files

**Save path** under qBittorrent in Settings says which folder a torrent is added with:

- **Client default** leaves it to qBittorrent: its own folder, or the category's.
- **Source location** is the folder the release is in, its hard links when [those are used](#keeping-your-files-as-they-are), or where it [is sent to](#sending-the-release-to-another-machine).
- **Template** is a folder you write yourself, with [file name tokens and filters](../token-replacer/flat.md#filters). Use it when folders differ per release, or when qBittorrent runs on another machine or in a container and sees them under another path.

| Template                                | The Matrix         | 300                |
| --------------------------------------- | ------------------ | ------------------ |
| `/media/movies/{title\|initial}`            | `/media/movies/T`  | `/media/movies/#`  |
| `/media/movies/{title\|no_article\|initial}` | `/media/movies/M`  | `/media/movies/#`  |

A template does not move files. They have to be there already, or qBittorrent finds nothing to seed and may start downloading the release. For a single release, change the folder under **Upload options**.

## Sending the Release to Another Machine

When your torrent client runs on a NAS, a server or a seedbox, fill in **Send releases to** under **Settings > General**: a share (`\\tower\media\movies`), or a remote of [rclone](https://rclone.org/) (`seedbox:movies`). On upload, NfoForge has the release there under its new names before it goes to any tracker. One you sent there yourself is used, and renamed if it still has its old names.

**Test the folder releases are sent to** looks for the folder with what is on the form, and changes nothing there.

[Seeding From Another Machine](../getting-started/seeding-elsewhere.md) has the steps for each, and what to do when it does not work.

## Keeping Your Files as They Are

With a folder picked for **Seed hard links from** in Settings, uploading does not rename your files. It makes hard links with the new names in that folder and seeds those. A hard link is a second name for the same data, so it takes no space, and deleting one name leaves the other.

- The folder has to be on the same drive or share as your releases. In Docker, both have to be in one volume.
- With qBittorrent's save location set to the source's folder, it seeds from the links by itself. With a fixed or default location, point that at the links' folder.
- A release whose names do not change is seeded from where it is.
- When an upload fails before it reached a tracker, its links are taken away again.

## Several Releases at Once

Tick releases on the **Releases** page to work on them together. Hold the left button and slide over the boxes, or Shift+click, for a range. The bar at the bottom says how many are picked, and how many of those the search or filter leaves out:

- **Change…**, for drafts, gives all of them the same trackers, the same release notes, or both. Everything else stays as it is on each.
- **Approve**, for drafts, approves those that are ready. One with a possible dupe or anything else to look at is left for you, and the page says why.
- **Delete…** deletes any of them from NfoForge, never the releases' own files. It lists them and asks first. NfoForge then no longer knows which trackers a finished one went to.

**Delete finished**, above the list, does that for every finished release the search finds, without ticking them. With the **Failed** filter on it is **Delete failed**. A release that may be on a tracker, though nobody could tell, is left out.

## Checking the Audio

The sound button at the top of a release's page draws the frequencies of an audio track. FFmpeg reads five minutes from the middle of the file, which can take a minute over a network. For a season it is the first episode.

Real lossless audio usually fades out toward the top. A hard edge along the whole length, often at 16 to 20 kHz, is a sign that the track was made from a lossy one. It is not proof: some recordings end there by themselves. The picture stays on the page, unless your template has the `audio_spectrum` token.

## Audio and HDR Graphs in the NFO

Three tokens put a picture in an NFO. Nothing is made or uploaded unless a tracker's template has one.

| Token | Picture | Needs |
| --- | --- | --- |
| `{{ audio_spectrum }}` | The frequencies of the first audio track | FFmpeg |
| `{{ dv_graph }}` | How bright Dolby Vision makes each frame | [dovi_tool](https://github.com/quietvoid/dovi_tool) |
| `{{ hdr10plus_graph }}` | How bright HDR10+ makes each frame | [hdr10plus_tool](https://github.com/quietvoid/hdr10plus_tool) |

A token is empty when the release has no such thing, so put it in an `if` to leave out its heading too:

```jinja
{% if dv_graph %}
Dolby Vision
{{ dv_graph }}
{% endif %}
```

- The pictures go to the image host each tracker's screenshots go to. A tracker whose screenshots go nowhere gets none.
- The review shows them before anything is sent, and says why one was left out.
- The HDR graphs work for HEVC video. The whole file is read once for them, which can take several minutes over a network. For a season it is the first episode.
- dovi_tool and hdr10plus_tool are in the Windows release and the Docker image. With a source checkout, put them on the `PATH` or give their paths under **Settings > Tools**.

## Comparing NFOs

**Compare**, above a tracker's NFO on the release page, shows only the lines that differ: from the NFO as the template made it, or from the one another tracker gets.

## Radarr, Sonarr and Scryer

If you use Radarr, Sonarr or [Scryer](https://github.com/scryer-media/scryer), they already know what your files are. Add each one under **Settings > Radarr, Sonarr and Scryer** with its address and API key, and press **Test**. There can be several of each, such as a second Radarr for 4K. Before it searches TMDB, NfoForge then asks them for the release by its name. When it is of a movie or series in their library, that one's TMDB, IMDb and TVDB IDs are used, and the Match card says so.

- In Scryer, make a key under **Settings > Profile > API keys**. A key that can only see the library is enough. Scryer is searched by title and year, and two titles it cannot tell apart are left to TMDB.
- Nothing in them is changed, and the paths there do not have to be the same as here.
- A release they do not know, or one of them that does not answer, is searched for on TMDB as usual.
- An ID you give yourself always comes first.
- They are asked from top to bottom: Sonarrs first for a name with a season or episode, Radarrs first for any other. The first one that knows the release settles it.
- Untick one to keep it without asking it.

## Your Group's Claims

If your group uses [Enc0re](https://github.com/jesterr0/enc0re) (0.5.0 or newer), NfoForge can ask it who has claimed a release before you upload it. Add the site under **Settings > Enc0re** with its address and a token from the site's **Account > API tokens**, and press **Test**. There can be several sites.

- A release's page says whether it is claimed, by whom and until when, and has a button to claim it or renew your claim.
- When somebody else has claimed it, the upload asks before it goes on (`claimed`). An upload that nobody follows stops there.
- **Claim what I upload, or renew my claim on it** does that by itself, just before the upload. It leaves alone what the site warns about, such as a release the group already has; the log says so.
- The **Claims** page lists your active claims, the one that runs out first on top, and the open requests nobody has claimed. `nfoforge claims` prints the same.
- Checking takes a read-only token. Claiming and renewing take one with read and write access.
- The site reads the release's file or folder name by your group's own rules, so a release of another group, or a single episode, is nothing to claim.
- A site that does not answer never stops an upload.

To install the group's plugins from the same site, see [Plugin Repositories](../plugins/repositories.md#on-an-enc0re-site).

## Several Profiles

A profile has its own trackers, credentials, names and other settings. **Settings → Profiles** makes a new one, copies one, opens another, and deletes one. With more than one, the picker at the top of the side menu changes between them too.

- **A copy** has every saved setting and credential of the first, except **Folder for new releases**: two profiles on one folder would each start a draft of the same release.
- **Deleting** moves the profile's file to `old_configs` inside the profiles folder. Its releases stay in its working folder. It is refused while something of it is being worked on, and the last profile cannot be deleted.
- **Each has its own look** (Settings → Appearance). One where nothing was picked looks as NfoForge comes.
- **To rename one**, copy it under the new name and delete the old one.

Templates and plugins are shared by every profile.

## Testing Your Torrent Client

Under **Settings → Torrent clients**, open a client and press **Test**. NfoForge logs in with what is on the form, saved or not, and says why when it does not work. A saved password or API key is only sent to the address it was saved with: to test another address, type it again or save first.

## Is It Seeding?

After an upload to qBittorrent, NfoForge waits until the files are checked, two minutes or longer for a big release, and says for each tracker whether the torrent seeds. When it does not, the reason is usually that qBittorrent looks for the files in another folder. **Check that it seeds**, in qBittorrent's settings, turns this off.

## A Folder for New Releases

Set **Folder for new releases** in Settings (General) and, while `nfoforge serve` runs, each release that appears in it becomes a draft on the Releases page. **Preset for new releases** fills them in; without one they go to the trackers ticked for new uploads.

- A release is taken once nothing in it has changed for a minute, and not while a file has an unfinished download's name (`.!qB`, `.part` and the like).
- What was in the folder when it was first looked at is left alone.
- Only what is directly in the folder counts: a file, or a folder as one release.
- These drafts always wait for you. Turning the review off, in Settings or in the preset, does not make them upload by themselves.

## Check Before Upload

**Upload** opens a last check before anything goes out, from a release's page and from the list on Releases. It has a tab for each tracker, which also says whether it goes up live or as a draft and with which promo. In a tab:

- **Send it to …** leaves the tracker out when you untick it.
- **Upload options** are the tracker's own, to change for this release only.
- **NFO** is first shown about as the tracker's page will, with its colors and the release's own screenshots in place. Each site draws it a little differently. **Text** has exactly what is sent, and can be edited.
- The title, the possible dupes and the screenshots are there to look at.

Above the tabs is what gets renamed, and the torrent client it is added to. **Back** closes it and sends nothing; what you changed is kept with the release. **Approve** opens the same check, since an approved release goes out later without asking. A release that uploads by itself, and **Upload approved**, do not show it.

## Approving Releases

**Approve**, next to **Upload**, opens [the last check](#check-before-upload) and then marks a release as fine without sending it yet. **Upload approved** on the Releases page then uploads every approved one, one after the other in the order they were approved. Nobody is asked anything meanwhile: a release with a possible dupe that was not there before, or a tracker that could not be checked, is left as a draft that says why, and the next one goes. A tracker that fails is tried again by itself, then reported. **Stop after this one** leaves the rest approved.

Changing an approved release takes its approval back. So does anything else that makes its review come out differently, a changed profile for one. Approvals outlast a restart of the server, but the uploads do not start again by themselves.

## Sending a Release to More Trackers

**Send to more trackers**, on the page of a release that was uploaded, opens it again with only its trackers, notes and review. The files, names and screenshots stay as they were uploaded, and it goes out with the torrent saved with it, so the files themselves may be gone. Trackers that have the release are not offered. The **X** leaves it as it was.

When nobody could tell whether an upload went through, the release's page asks: look on the tracker, then say whether it is there. Until then it is not sent there again. A release can also be renamed there, or deleted from NfoForge, which forgets which trackers it went to.

## Stopping an Upload

There are two buttons while a release uploads:

- **Stop the upload** finishes the tracker it is at, and leaves the rest.
- **Cancel now** ends everything at once, after you confirm it. The program that hashes or takes screenshots is killed, image uploads are dropped, and nothing more is sent to a tracker.

What a tracker was sent already cannot be taken back. If it has not answered within five seconds, its row says that it may have the release: look there before you upload again. A tracker that took the release keeps it, and the torrent is still added to your torrent client. Images that were uploaded stay on their host.

A plugin that is at work is not interrupted: the upload ends once it is done.

## When NfoForge Stops During an Upload

If NfoForge is closed while it sends a release, nobody can tell from here which trackers got it. The release's page lists the ones it was going to:

1. Look on each tracker for the release.
2. Tick the ones that have it.
3. Press **Open it again**.

The release opens for the others, with its duplicate check done again. Nothing is sent until you press **Upload**.

## Notifications

NfoForge can tell you when a release needs you, so the page does not have to stay open. Put an address in **Settings → General → Webhook for notifications**, save, and press **Send a test notification**.

- **Discord:** in the channel's settings, make a webhook under **Integrations** and copy its URL.
- **Anything else** that takes JSON (Home Assistant, n8n, your own script) gets a `POST` with `event`, `release`, `title` (both in one line), `text` and `profile`.

| Event      | When                                             |
| ---------- | ------------------------------------------------ |
| `review`   | A release is ready to look over                  |
| `question` | A release has a question                         |
| `uploaded` | An upload finished                               |
| `made`     | The files were made, with uploads off            |
| `failed`   | An upload failed, or did not reach every tracker |

The address works like a password: anyone who has it can post there. It is never shown again after saving, nor written to the log. Leave it empty for no notifications.

## The Tray Icon

On Windows, closing the browser tab leaves NfoForge running with its uploads. Right-click its icon for:

- **Open NfoForge** opens the page (a double-click does too). Running **NfoForge.exe** again does the same.
- **Enable network access…** lets your other devices open the page. See below.
- **Quit** stops NfoForge. During an upload it asks first.

If port 8766 is taken, the next free one is used.

## From Another Device

1. Set a login first, under **Settings → Login**. Without one, anyone who can reach the port can use NfoForge with your trackers.
2. Right-click the tray icon and choose **Enable network access…**.
3. Quit NfoForge and start it again. If Windows Firewall asks, allow it on **private networks** only.
4. On the other device, open the address the tray menu shows, such as `http://my-pc:8766`.

With `nfoforge serve` or Docker, `--host 0.0.0.0` does the same (the image has it set). A page opened by a host name NfoForge does not know is refused, which keeps other web pages from reaching it through your browser: add the name to `--allow-host` or `NFOFORGE_ALLOW_HOST`.

## Login

There is none until you set one under **Settings → Login**. **Only away from home** skips it for this machine and your local network; **Always** asks everyone.

Plain HTTP sends the password as it is. To reach NfoForge from outside your network, put it behind a proxy with HTTPS rather than opening its port on your router.

Forgot the password? Quit NfoForge, delete `auth.json` from the data folder, and start it again.

While other devices can reach the page and no login is set, a warning says so on every page. **Don't show again** hides it in that browser.

## API Key

**Settings → Login** also makes a key for scripts. It can list and start drafts, nothing else, and a draft it starts always waits for you, also with the review turned off. The key is shown once; a new one takes its place.

```sh
curl -H "X-Api-Key: KEY" --json '{"path": "/data/Movie.2024.1080p.mkv"}' http://my-pc:8766/api/profiles/config/drafts
```

`config` is the profile's name. Next to `path`, which is the server's, it takes `preset` and `trackers`. In qBittorrent, **Run external program on torrent finished** can send this with `%F` as the path.

## Logs and Reports

**Settings → Logs** shows the logs and downloads them. **Copy a report** puts together the version, your plugins, the profile's check and the end of the log, for asking for help. Keys, passwords and your home folder are taken out; names of releases and trackers are not, so read it before you post it.

## Storage

What MediaInfo says of a file is kept in `cache/mediainfo` in the data folder, so a pack on a slow share is read once, also when NfoForge is restarted halfway. A file that changed is read again. The folder can be deleted at any time.

**Settings → Backup and storage** shows what the profile's working folder takes up, and clears screenshots, torrents and NFOs that have not changed for a number of days. Finished releases can go too; they can then not be sent to more trackers. What a release that is not finished needs is always kept.

## Backup

**Settings → Backup and storage** also saves every profile and NFO template to a ZIP, and brings one back, here or on another machine. With keys and passwords in it the file is not encrypted, so keep it somewhere safe. From another device this needs a login. See [Backing Up](../cli/command-line.md#backing-up) for what is not in it.

---

The film in the pictures is [Big Buck Bunny](https://peach.blender.org/), (c) copyright 2008, Blender Foundation, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
