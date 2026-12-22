# Command Line

NfoForge can run a release from a path to its trackers without the desktop app:

```bash
nfoforge upload "/media/The.Movie.2024.1080p.BluRay.x264-GRP.mkv" --trackers ATH
```

It runs the same steps the wizard does, reading the same config profiles, and asks the same questions. When nobody is there to answer them, it stops instead of guessing.

!!! note "Running it" A release ships the command line as its own download, `nfoforge-cli` (`nfoforge-cli.exe` on Windows), separate from the desktop app and without Qt, so it runs on a server with no display or graphics libraries. From a source checkout, run `uv run nfoforge ...` (or `uv run python -m nfoforge.cli ...`); the command line does not need the `gui` extra. This page writes `nfoforge` throughout; with a release, type `nfoforge-cli` instead. For a server, a [Docker image](docker.md) carries the command line and every tool it runs.

!!! warning "Plugins that use Qt" A plugin that imports Qt when it loads cannot load in the command line, which has no Qt; the command line reports it as not loaded and carries on without it. A plugin that adds a wizard page avoids this by [naming the page as a string](../plugins/plugin-system.md#wizard-pages), so its other capabilities still work here.

## First-Time Setup

If you have used the desktop app on this machine, there is nothing to do. Otherwise, run:

```bash
nfoforge setup
```

It does what the desktop app does the first time it starts:

1. Sets up the data folder, offering to import the settings of a previous NfoForge installation. The previous installation is copied from, never changed.
2. Creates a profile, if there is none.
3. Upgrades any profile written by an older NfoForge, keeping a copy of the old one in `old_configs`.
4. Offers to update templates that use tokens which have since been renamed, keeping a copy of each.

Each step does nothing when there is nothing to do, so it is safe to run again, for example after an upgrade. Other commands tell you when it is needed.

Without a terminal to ask at, say what to import up front:

| Option | What it does |
| --- | --- |
| `--import-from PATH` | Import from the previous installation in this folder. On a data folder already set up, it imports the way **Settings** does: nothing is overwritten, and anything that clashes is set aside in `migration-conflicts` |
| `--no-import` | Start fresh |
| `--update-templates` | Update templates without asking |

```bash
nfoforge --data-dir /config setup --no-import
```

## Profiles

Every command reads a config profile, read-only, so it is safe to run while the desktop app is open. The one exception is `config edit`, which you run to change it. With one profile it is used automatically; with several, name one:

```bash
nfoforge --config main upload ...
```

Set up trackers, templates, image hosts and torrent clients in the desktop app, or by [editing the profile](#editing-a-profile-by-hand) with `nfoforge config edit`. `nfoforge config path` prints where the profile's `.toml` file and the rest of the data folder are.

### Editing a Profile by Hand

```bash
nfoforge --config main config edit
```

Opens the profile in your editor: `$VISUAL`, else `$EDITOR`, else Notepad on Windows, or the first of `nano`, `vim` and `vi` found elsewhere. When you close the editor the profile is loaded the way a run would load it:

- **It loads:** the original is kept in `old_configs`, and [`config check`](#checking-a-profile) runs on the new one.
- **It does not load:** the error is shown and you choose: **e**dit again, **r**estore the original, or **k**eep it anyway (nothing runs with it until it is fixed).
- **Nothing changed:** nothing is kept, and you are told if the profile did not load to begin with.

`config edit` waits for the editor to close. An editor that returns at once, such as VS Code, needs its wait flag: `EDITOR="code --wait"`. The desktop app writes its own copy of the profile whenever it saves a setting, so close it before editing a profile it has open.

A profile is a plain TOML file. A setting with a fixed set of choices is written by name, with its choices in a comment beside it, so you can change it without looking anything up:

```toml
crop_mode = "AUTO" # one of: DISABLED, AUTO, MANUAL
ss_mode = "ADV_SS_COMP" # one of: BASIC_SS_GEN, SIMPLE_SS_COMP, ADV_SS_COMP
```

A name is read without regard to case, and the label the desktop app shows (`"Automatic"`, `"Advanced Comparison"`) works too. A name that is none of the choices stops the profile from loading, naming the setting and its choices:

```text
error: Invalid value at screenshots.crop_mode: 'AUTOO' is not one of DISABLED, AUTO, MANUAL
```

Yes/no settings are `true` or `false`. Run `nfoforge config check` after editing to see that the profile loads and is ready to upload.

### Listing Trackers and Presets

```bash
nfoforge trackers
nfoforge presets
```

`trackers` lists the profile's trackers in its order: the [code](#tracker-codes) to name each by, whether uploads are on, whether its credentials are filled in (`set`, `none`, or `1 of 2`; optional ones such as a two-factor seed are not counted), and its NFO template. `presets` lists each [preset](#presets) and only the settings it gives; everything else comes from the profile. Neither prints a credential.

### Checking a Profile

```bash
nfoforge --config main config check
```

Reports everything that would stop an upload, all at once, without uploading anything:

- **Problems** stop a run: a tracker with no NFO template or with uploads disabled, a template that no longer exists, an image host switched on without its credentials, a tool set to a file that is not there, a preset naming a tracker or image host that does not exist.
- **Warnings** may be deliberate: a tracker credential left empty, or FFmpeg not being set (so no screenshots can be generated).

It checks the trackers your presets name and every tracker with a credential filled in. Name others with `--trackers A,B`. It exits with `1` when there is a problem, so it can gate a script.

Profiles are read from the same data folder the desktop app uses. To use another one, give `--data-dir` before the command, or run a portable release; see [Where Your Settings Are Kept](../getting-started/install.md#where-your-settings-are-kept).

```bash
nfoforge --data-dir /config --config main upload ...
```

## Uploading

```bash
nfoforge upload PATH --trackers ATH,HUNO [options]
```

Trackers are never inferred from the profile: name them with `--trackers` or a [preset](#presets).

### Tracker codes

Name a tracker by its short code or its full name, in any case: `--trackers tl,bhd` and `--trackers TorrentLeech,BeyondHD` are the same. Presets and `config check --trackers` take them too.

| Code | Tracker | Code | Tracker |
| --- | --- | --- | --- |
| `ATH` | Aither | `OE` | OnlyEncodes |
| `BHD` | BeyondHD | `PTP` | PassThePopcorn |
| `BLU` | Blutopia | `RFX` (or `RF`) | ReelFliX |
| `DP` | DarkPeers | `SHRI` | ShareIsland |
| `FNP` | FearNoPeer | `SP` | SeedPool |
| `HDB` | HDBits | `SPD` | SpeedApp |
| `HUNO` | HUNO | `TL` | TorrentLeech |
| `LST` | LST | `ULCX` | UploadCX |
| | | `UTP` | UTP |
| | | `YUS` | Yu-scene |

Before any work starts, the run checks everything it can without reading the release: that the trackers exist, are enabled and have an NFO template, and that `--image-host` and `--screenshot-dir` are usable. An unattended run also checks that every prompt token the templates ask for has a `--token`. Every problem found is reported at once, and nothing is renamed, generated or uploaded.

| Option | What it does |
| --- | --- |
| `--tmdb-id`, `--imdb-id`, `--tvdb-id` | Identify the release instead of searching for it |
| `--season`, `--episode` | Numbering for a single file whose name has none |
| `--rename` / `--no-rename` | Rename the files (and confirm the rename), or keep their names |
| `--filename-token TEMPLATE` | Rename with this template instead of the profile's |
| `--override NAME=VALUE` | Force a file/title token's value (repeatable) |
| `--token NAME=VALUE` | Answer an NFO template's prompt token (repeatable) |
| `--screenshots N` / `--screenshot-dir DIR` / `--no-screenshots` | Generate N, use existing images, or none |
| `--release-notes TEXT` | Notes for the `release_notes` token of its NFOs; `@FILE` reads them from a file |
| `--image-host NAME` | Upload every tracker's screenshots here, e.g. `Pixhost` (`Disabled` for none) |
| `--source FILE` | The source the release was encoded from: screenshots become source/encode comparisons |
| `--script FILE` | The encode's script, for the comparison's crop and resize (needs `--source`) |
| `--review-screenshots` | Pick the screenshots from a review page instead of automatically |
| `--skip-dupe-check` | Upload without checking the trackers for duplicates |
| `--review` / `--no-review` | Show each tracker's title, NFO and possible duplicates, and wait for a yes, before anything is sent (see [Reviewing an upload](#reviewing-an-upload)) |
| `--no-inject` | Do not hand the torrent to any torrent client |
| `--dry-run` | Work everything out and report it; rename, generate and upload nothing |
| `--answer ID=VALUE` | Answer a question in advance (see [Questions](#questions)) |
| `--plugin-opt KEY=VALUE` | A setting for the profile's input plugin (repeatable; see [Input plugins](#input-plugins)) |

Without `--image-host`, each tracker uses the image host it last used in the desktop app. A tracker with none uploads no screenshots, and the run says so.

Screenshots are generated as the desktop app would, then chosen automatically: evenly spaced frames, up to the profile's maximum, with each source/encode comparison pair kept together. If the profile's screenshot count (or `--screenshots N`) is below its minimum, the minimum is generated instead.

With `--source`, the screenshots are comparisons of the release's first file against that source, using the desktop app's comparison mode setting (an advanced comparison needs FrameForge). FrameForge checks the sync; if it cannot confirm it, the run asks (`screenshots:sync`) and points at the sync images. A full disc is never compared.

### Reviewing screenshots

`--review-screenshots` generates the profile's full screenshot count, writes `review.html` next to the images, and asks which to use (`screenshot_pick`). The page shows every candidate, numbered, with the automatic selection ticked. Click one to view it full size: the arrow keys move, Space flips between source and encode, `P` picks it. The page shows the answer to give: the numbers picked (`2,5,7`, `1-4`), or `auto` for the automatic selection.

```bash
nfoforge upload PATH --trackers ATH --source SOURCE.mkv --review-screenshots --mode safe
# open the review.html the run names (the folder can be copied elsewhere), then:
nfoforge jobs answer 4fHb2 2,5,7,9
```

The page links its images by relative path, so on a headless server you can copy the `images` folder to another computer and open it there. A resumed job reuses the images it generated before it stopped, so the ones you reviewed are the ones uploaded. An unattended run with `--review-screenshots` is refused before it starts, unless `--answer screenshot_pick=...` is given.

A dry run generates no screenshots, except an interactive one with `--review-screenshots`: it generates them and asks for the pick, so the review can be tried out. It still stops before anything, images included, is uploaded.

### Reviewing an upload

`--review` stops once everything is worked out and before anything is sent: no screenshot has gone to an image host and no tracker has the release. No file is renamed either: the review shows the new names, and the files get them when it is answered. It shows each tracker's title, NFO, screenshot count and possible duplicates, as one question, `overview`. Answer `yes`, or name the trackers to upload to:

```bash
nfoforge upload PATH --trackers ATH,LST --review --mode safe
nfoforge jobs show 4fHb2          # read the titles and NFOs
nfoforge jobs answer 4fHb2 ATH    # upload to Aither only
```

A tracker that may already have the release, or could not be checked, says so and is left out of a `yes`; name it to upload anyway. Duplicates are not asked about separately then.

Links to `nfoforge.invalid` in the NFO stand in for the screenshots, and become the real ones once those are uploaded. To change an NFO on the command line, answer with JSON: `{"trackers": ["ATH"], "nfos": {"ATH": "the whole NFO"}}`; the web UI edits it in place. An upload is refused if a stand-in link is left in an edited NFO.

Before making screenshots, a reviewed run looks for duplicates. When every tracker may already have the release it asks whether to go on (`dupes_found`), so none are made for nothing.

The desktop app cannot open a job that is waiting for its review with files still to rename; answer it here or in the web UI.

A job whose state is `draft` was started through the web UI's server and is worked on and uploaded there; `jobs resume` and the desktop app refuse it.

A reviewed run that stops or fails before it reaches a tracker is reviewed again when it is resumed in the web UI or at a terminal, with the changes made to its NFOs. An unattended run with `--review` is refused before it starts, unless `--answer overview=...` is given.

### Input plugins

A profile can hand its input to a plugin: the **Wizard input** plugin in Settings → Plugins, which in the desktop app replaces the input page. On the command line the plugin's input preparer does that page's work instead: it reads PATH its own way, asks what it needs to know as [questions](#questions), and gathers the release's files. Its questions have ids starting `plugin:`, e.g. `plugin:myplugin:version`, and are answered like any other.

`--plugin-opt KEY=VALUE` gives the plugin a setting, such as a folder to read from; the plugin's own documentation lists its keys. Presets can set them as a `plugin_options` table. Never pass a password or API key this way: the shell keeps a history and the job keeps its options. A plugin asks for a secret as a question instead, and the answer is never written into a job, so a resumed run asks for it again.

A run is refused before it starts when the profile's input plugin is not loaded, or has an input page but no input preparer: that page only runs in the desktop app. Choose no wizard input plugin in a profile kept for the command line, or use the desktop app.

## Questions

Some calls are left to a person: which search result is the release, whether to rename, whether to upload past a possible duplicate, what goes in a template's prompt tokens. What happens at one depends on `--mode`:

| Mode          | At a question                                                  |
| ------------- | -------------------------------------------------------------- |
| `interactive` | Asks at the terminal. The default when there is one.           |
| `safe`        | Saves the run as a job waiting for input, and stops.           |
| `unattended`  | Stops, naming the option that answers the question in advance. |

With no terminal -- a pipe, cron, `--no-input` -- an interactive run is treated as unattended.

### The full-screen interface

At a terminal, an interactive run opens a full-screen view: the stages, the progress and the log, with each question asked as a form when it comes up. It works over SSH, inside tmux or screen, and in an 80x24 terminal.

| Question | Keys |
| --- | --- |
| yes/no | `Y` or `N`, or the buttons |
| one choice | the arrow keys, then Enter |
| several choices | Space ticks, Enter is done |
| a value, fields | Enter moves to the next field, and is done on the last |
| a value per row | a picker per row (type to search it), Ctrl+S is done |
| screenshots | a numbered list: the arrow keys move, Space picks, `A` goes back to the automatic picks, `O` opens the review page, Enter is done |
| an upload review | Tab moves between the text, the trackers (Space ticks) and the Upload button |

Ctrl+Q stops the run at the question on screen, as declining at a prompt does. While the run is working, Ctrl+Q stops it at its next question; a second Ctrl+Q leaves straight away. When the run ends the screen stays, so the log can be read, until Enter closes it. The warnings and errors are then printed again in the terminal, followed by how the run ended.

The terminal lists the screenshots by number and frame without showing them; open the review page with `O` (or `o` at the line prompt) to see them.

On a desktop `O` opens it in the browser. Over SSH, or with no display, it serves the page's folder instead, read-only and on the server's own loopback address (`127.0.0.1`) only, until the question is answered, and shows the address and the tunnel that reaches it:

```text
Review page: http://localhost:8765/review.html
From your own computer, first run: ssh -L 8765:localhost:8765 me@203.0.113.5
```

Run the `ssh -L` command on your own computer (or add `LocalForward 8765 localhost:8765` to its `~/.ssh/config` once), then open the address there. The page only shows the images: type the picks in the terminal. `--review-port PORT` changes the port; if it is taken, a free one is used and named.

`--plain` asks line by line instead, as does a source install without the `tui` extra (`uv sync --extra tui`; the release includes it).

A search result is taken without asking when it is the clear best title-and-year match. It is asked about when no result is a confident match, when two results share a title and year (a remake), or when the title was read only from folder names.

Answer questions in advance with `--answer`, using the question's id, which every stop reports:

```bash
nfoforge upload PATH --trackers ATH --mode unattended --answer search_result=603
```

Each question takes one form of answer, which `jobs show` names. An answer that does not fit is refused at that question, saying why, so it can be answered again:

| Form | Answer with | Example |
| --- | --- | --- |
| yes/no | `yes` or `no` | `--answer rename=yes` |
| one choice | one of the listed options | `--answer playlist=00800` |
| several choices | a JSON list, or options separated by commas | `--answer 'plugin:x:tracks=["1","3"]'` |
| a value | text, or a number where one is asked for | `--answer mal_id=1535` |
| fields | a JSON object of field to value | `--answer 'prompt_tokens={"prompt_notes":"hi"}'` |
| a value per row | a JSON object of row to answer | `--answer 'episode_mapping={"a.mkv":"S01E02"}'` |
| screenshots | numbers, ranges, or `auto` | `--answer screenshot_pick=1,4,7` |
| a review | `yes`, trackers, or a JSON object of `trackers` and `nfos` | `--answer overview=yes` |

### When an upload fails

An interactive run also asks when something goes wrong during the upload, once its automatic retries are spent:

| Question | When | Answers |
| --- | --- | --- |
| `upload_retry` | A tracker's upload failed, or its torrent could not be added to your client | try again, skip this tracker, or stop |
| `image_retry` | Screenshots did not reach their image host | send the missing ones again, wait longer for the host, send them all to another host, or stop |
| `two_factor` | PassThePopcorn wants a two-factor code: no TOTP secret is set, or its code was refused | the code, or nothing to give up |

When the tracker may already have the release, the question says so and skipping is selected instead of trying again. Stopping saves the run as a failed job that `jobs resume` carries on, unless a tracker has, or may have, the release: it is then archived.

These are asked only while you are there. Safe and unattended runs skip the tracker (or fail the run, for screenshots) as they always have, and `--answer` does not apply to these questions.

## Jobs

A safe-mode run that stops is kept as a job, with everything done so far:

```bash
nfoforge jobs list --waiting
nfoforge jobs show 4fHb2          # what it is waiting on
nfoforge jobs answer 4fHb2 603    # answer it and carry on
nfoforge jobs answer 4fHb2        # at a terminal: ask it in the full-screen interface, then carry on
```

An unattended run that stops at a question is kept too, as a failed job holding the question, so `jobs answer` works on it the same way.

A job is named by its id, or any unambiguous start of it. `jobs resume JOB --answer ID=VALUE` resumes a waiting or failed job with any answers. The profile is checked again first, since it may have changed since the job was saved; if it can no longer do what is left, the job is left as it was, to resume once the profile is fixed. A finished run is archived like a desktop run, so trackers can be added to it later from the Jobs dialog. So is a run that failed after a tracker had the release: it cannot be resumed from the command line, since that could upload the release twice, but the remaining trackers can be added from the Jobs dialog.

## Presets

A preset is a named set of options, kept in the config profile. Make one on the [web UI](#the-web-ui)'s Presets page, or add it to the profile's `.toml` file by hand:

```toml
[presets.bhd-encode]
trackers = ["BHD"]
image_host = "Pixhost"
screenshot_count = 6
rename = true
mode = "unattended"
token_overrides = { edition = "Directors Cut" }
```

```bash
nfoforge upload PATH --preset bhd-encode
```

An option given on the command line wins over the preset, and the preset wins over the profile. Token tables and `plugin_options` merge. A preset can set `trackers`, `image_host`, `screenshot_count`, `no_screenshots`, `review_screenshots`, `rename`, `filename_token`, `mode`, `skip_dupe_check`, `review`, `no_inject`, `token_overrides`, `prompt_tokens` and `plugin_options`. A misspelled key stops the profile from loading, naming it.

## Searching

```bash
nfoforge search PATH [--query "The Movie 2024"]
```

Lists TMDB's results for the release, marking the one an upload would take.

## The Web UI

```bash
nfoforge serve [--host ADDRESS] [--port PORT] [--allow-host NAME] [--allow-origin ORIGIN] [--open]
```

Serves NfoForge's web UI, on `http://127.0.0.1:8766` unless told otherwise (`--host 0.0.0.0` serves it on every address). The web UI is new, and will replace the desktop app over time. It has four pages, with a picker for the profile when there are several:

- **Upload** starts a release: pick it from the server's folders (or paste its path), a preset and the trackers. **Start** opens it on [a page of its own](#the-release-page). Several can be started at once with the same preset and trackers: tick them in the browser, or **Add another** path. Each gets its own page, listed on Releases, and one that can't start is named without holding up the others. When a plugin reads the release, its options (`--plugin-opt`) are offered too, and an input plugin that only works in the desktop app is named before anything starts. A saved job that is carried on shows its stages, progress and log here, and its questions are asked on the page, [the review](#reviewing-an-upload) among them. **Stop and save the job** at a question saves it. An upload or image host that fails [is asked about](#when-an-upload-fails) here too.
- **Releases** lists the run going on and the saved jobs, to filter by state or find by name. A draft opens on its release page. **Upload approved** sends [the approved ones](#approving-releases). Opening one that has a question answers it and carries it on (`jobs answer`, `jobs resume`).
- **Presets** makes, changes and deletes [presets](#presets). A release's page can also be saved as one, without what fits that release alone. Picking a preset with trackers on Upload ticks them.
- **Settings** edits the profile, a section at a time (or find a setting by name). It also holds the profile's check and where its files are (`config check`, `config path`), whether each tracker is set up, the plugins that loaded or why one did not, and the page's login.

One run goes at a time, in the server: closing the tab leaves it waiting at its question until the page is opened again. The side menu shows it from every page, and the browser tab's title follows its progress. Press `?` for the keyboard shortcuts.

In Settings, Save writes only what changed, keeps the previous file in `old_configs`, and refuses a change that would stop the profile loading, saying why. Changes not saved yet are kept while you look at other pages, but not when the tab is closed or reloaded. If the desktop app or `config edit` saved the file since the page read it, Save refuses and asks for a reload, which keeps your changes. Credentials are never shown, only whether each is filled in; type a new one to replace it. What only the desktop app uses is left out. A profile that does not load opens there too, to be fixed. Installing a plugin is still done by copying it into the plugins folder and restarting the server.

Some sections do more than list settings:

- **Trackers** are split into yours and those not set up. Their upload order is dragged into place, or moved with the arrow buttons.
- **Movies** and **Series** show what each name comes out as while you change it, made from an example release. **Naming rules** does the same for the title clean-up rules, on a title you type.
- **Image hosts** also holds your Chevereto sites: V4 sites take an API key, V3 sites a login.
- **Templates** edits the NFO templates themselves: their text with its tokens and blocks in color, a list of tokens to insert, a preview filled in from an example or from one of your drafts, and which trackers use each. A draft's preview is the NFO its tracker would get, with stand-ins for screenshots not uploaded yet; it goes by the saved settings. **Rename** changes the name in every profile and draft that uses the template. A template is saved with its own button, as every profile shares it. A deleted one is moved to `deleted` inside the templates folder.
- **User tokens** are your own `usr_` tokens, for names or for NFOs. Each can say what it is for, which is shown wherever tokens are listed, in the desktop app too.

Templates run in Jinja's sandbox: a template can use its tokens, filters and blocks, but cannot reach into Python.

From a source checkout the web UI needs the `server` extra (`uv sync --extra server`) and a build of the page (`npm ci` and `npm run build` in `web/`); the [Docker image](docker.md#the-web-ui) has both.

There is no login until you set one on the page, so serve beyond this machine only on your own network. A page opened by a host name rather than an address needs that name in `--allow-host` (or `NFOFORGE_ALLOW_HOST`, comma-separated); `NFOFORGE_HOST` and `NFOFORGE_PORT` set the address and port. Deleting `auth.json` from the data folder while NfoForge is stopped turns the login off.

### The release page

A release started on the Upload page gets a page with a card for each of its parts. A card shows one line of what it holds and whether it is ready, and opens by itself when it needs you.

- **Match** is what TMDB found. **Not this one** searches again, or takes an ID. **Title to use** offers the other titles TMDB has for it, and a Blu-ray with several playlists can be switched to another one.
- **Episodes**, for a series, says which episode each file is. Change a season, its episodes (`1-2` or `1,3` for a file with several) or a title in the list; the arrow takes a file back to how it was matched. **Numbered in** picks which of TVDB's orderings the files follow, with how well each fits them, and **Named as** the pattern their names use. A file with no episode, two files on the same one, and a file name with another episode's title are pointed out. **Look an episode up on TVDB** searches the show's episodes. Choosing another match clears what was changed here.
- **Names** has the new file names and the values they are made of. Each says where it came from (the file name, the profile, or you), and one you set can go back to what was found. For a pack these are the folder's and the title's; under **Each episode** every file has its own edition, repack, service and so on, set one at a time or for all.
- **Screenshots** shows the picked ones. Pick others, make new ones or another number of them, compare with the source, or use none. **Where they come from** also takes your own: a folder of images on the server, or the links an image host gave you, which are used as they are. For a comparison, the page says how the source is cropped when it differs in size from the encode, and lets you set the crop yourself and move the source by some frames when the two are out of step.
- **Trackers** has the possible dupes, and an image host and NFO template for each tracker. These are for this release only. A tracker that may already have the release is left out until you tick **Upload anyway**. With qBittorrent in use, the folder it finds the release in can be changed here too.
- **Notes** holds the release notes, which can be kept under a name and used again, the encode logs (the `encode_logs` token), and whatever the NFO templates ask for.
- **Review** shows each tracker's title, NFO and screenshots. An NFO can be edited there. If the release changes after that, the page says so and lets you keep yours or take the new one.

Every change is saved at once, and only the parts that depend on it are worked out again, so a release can be left and opened later from **Releases**. Nothing is sent and no file is renamed until you press **Upload**, which lists what it is about to do. With **Review each upload before it goes out** turned off in Settings (General), or `review = false` in the preset, a release uploads by itself once it is ready. It still waits when something needs you, when a tracker may already have it, or once you change anything on its page. The page then shows how each tracker goes, with a failure's question on its tracker. An upload that fails before it reaches a tracker leaves the release as it was, to change and upload again. **Give the files their old names back** undoes the rename.

### A folder for new releases

Set **Folder for new releases** in Settings (General) and, while `nfoforge serve` runs, each release that appears in it becomes a draft on the Releases page. **Preset for new releases** fills them in; without one they go to the trackers ticked for new uploads.

- A release is taken once nothing in it has changed for a minute, and not while a file has an unfinished download's name (`.!qB`, `.part` and the like).
- What was in the folder when it was first looked at is left alone.
- Only what is directly in the folder counts: a file, or a folder as one release.
- These drafts always wait for you. Turning the review off, in Settings or in the preset, does not make them upload by themselves.

### Approving releases

**Approve**, next to **Upload**, says a release is fine as it is without sending it yet. **Upload approved** on the Releases page then uploads every approved one, one after the other in the order they were approved. Nobody is asked anything meanwhile: a release with a possible dupe that was not there before, or a tracker that could not be checked, is left as a draft that says why, and the next one goes. A tracker that fails is tried again by itself, then reported. **Stop after this one** leaves the rest approved.

Changing an approved release takes its approval back. So does anything else that makes its review come out differently, a changed profile for one. Approvals outlast a restart of the server, but the uploads do not start again by themselves.

### Sending a release to more trackers

**Send to more trackers**, on the page of a release that was uploaded, opens it again with only its trackers, notes and review. The files, names and screenshots stay as they were uploaded, and it goes out with the torrent saved with it, so the files themselves may be gone. Trackers that have the release are not offered. The **X** leaves it as it was.

When nobody could tell whether an upload went through, the release's page asks: look on the tracker, then say whether it is there. Until then it is not sent there again. A release can also be renamed there, or deleted from NfoForge, which forgets which trackers it went to.

## Exit codes

| Code | Meaning                                                      |
| ---- | ------------------------------------------------------------ |
| 0    | Done                                                         |
| 1    | Failed                                                       |
| 2    | The command line was wrong                                   |
| 3    | Stopped at a question nobody answered; nothing was published |
| 4    | Saved as a job waiting for input                             |
| 5    | Finished, but at least one tracker did not upload            |
