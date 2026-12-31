# Command Line

NfoForge can run a release from a path to its trackers in a terminal:

```bash
nfoforge upload "/media/The.Movie.2024.1080p.BluRay.x264-GRP.mkv" --trackers ATH
```

It runs the same steps the [web UI](../web-ui/web-ui.md) does, reading the same config profiles, and asks the same questions. When nobody is there to answer them, it stops instead of guessing.

!!! note "Running it" A release ships the command line as its own download, `nfoforge-cli` (`nfoforge-cli.exe` on Windows). It runs on a server with no display or graphics libraries. From a source checkout, run `uv run nfoforge ...` (or `uv run python -m nfoforge.cli ...`). This page writes `nfoforge` throughout; with a release, type `nfoforge-cli` instead. For a server, a [Docker image](docker.md) carries the command line and every tool it runs.

## First-Time Setup

If NfoForge is already set up on this machine, there is nothing to do. Otherwise, run:

```bash
nfoforge setup
```

It does this:

1. Sets up the data folder, offering to import the settings of a previous NfoForge installation. The previous installation is copied from, never changed.
2. Creates a profile, if there is none.
3. Upgrades any profile written by an older NfoForge, keeping a copy of the old one in `old_configs`.
4. Offers to update templates that use tokens which have since been renamed, keeping a copy of each.

Each step does nothing when there is nothing to do, so it is safe to run again, for example after an upgrade. Other commands tell you when it is needed.

Without a terminal to ask at, say what to import up front:

| Option | What it does |
| --- | --- |
| `--import-from PATH` | Import from the previous installation in this folder. On a data folder already set up, nothing is overwritten, and anything that clashes is set aside in `migration-conflicts` |
| `--no-import` | Start fresh |
| `--update-templates` | Update templates without asking |

```bash
nfoforge --data-dir /config setup --no-import
```

## Profiles

Every command reads a config profile, read-only, so it is safe to run while the web UI is running. The one exception is `config edit`, which you run to change it. With one profile it is used automatically; with several, name one:

```bash
nfoforge --config main upload ...
```

Set up trackers, templates, image hosts and torrent clients in the web UI, or by [editing the profile](#editing-a-profile-by-hand) with `nfoforge config edit`. `nfoforge config path` prints where the profile's `.toml` file and the rest of the data folder are.

### Editing a Profile by Hand

```bash
nfoforge --config main config edit
```

Opens the profile in your editor: `$VISUAL`, else `$EDITOR`, else Notepad on Windows, or the first of `nano`, `vim` and `vi` found elsewhere. When you close the editor the profile is loaded the way a run would load it:

- **It loads:** the original is kept in `old_configs`, and [`config check`](#checking-a-profile) runs on the new one.
- **It does not load:** the error is shown and you choose: **e**dit again, **r**estore the original, or **k**eep it anyway (nothing runs with it until it is fixed).
- **Nothing changed:** nothing is kept, and you are told if the profile did not load to begin with.

`config edit` waits for the editor to close. An editor that returns at once, such as VS Code, needs its wait flag: `EDITOR="code --wait"`.

A profile is a plain TOML file. A setting with a fixed set of choices is written by name, with its choices in a comment beside it, so you can change it without looking anything up:

```toml
crop_mode = "AUTO" # one of: DISABLED, AUTO, MANUAL
ss_mode = "ADV_SS_COMP" # one of: BASIC_SS_GEN, SIMPLE_SS_COMP, ADV_SS_COMP
```

A name is read without regard to case, and the label the web UI shows (`"Automatic"`, `"Advanced Comparison"`) works too. A name that is none of the choices stops the profile from loading, naming the setting and its choices:

```text
error: Invalid value at screenshots.crop_mode: 'AUTOO' is not one of DISABLED, AUTO, MANUAL
```

Yes/no settings are `true` or `false`. Run `nfoforge config check` after editing to see that the profile loads and is ready to upload.

### Changing One Setting

```sh
nfoforge config get tracker.aither          # every setting under a name
nfoforge config set general.timeout 90
nfoforge config set tracker.aither.api_key  # asks for it, unseen
```

`config get` never shows a credential, only whether it is set. Leave a credential's value out of `config set`, so it stays out of your shell's history: it is asked for, or read from standard input. A change that would stop the profile loading is refused, and the old file is kept in `old_configs`.

### More Than One Profile

```bash
nfoforge config new anime               # with the settings NfoForge comes with
nfoforge config new anime --from main   # a copy, credentials included
nfoforge config delete anime
```

A copy does not take over the folder for new releases. A deleted profile's file is kept in `old_configs`. The last one cannot be deleted, and while the web UI is running it is done there, under **Settings → Profiles**.

### Backing Up

```sh
nfoforge config backup nfoforge.zip
nfoforge config restore nfoforge.zip
```

A backup has every profile and NFO template. `--with-credentials` keeps the keys and passwords in it, and the plugins' settings; the file is not encrypted, so treat it like the passwords themselves. Saved jobs, plugins, login cookies and the web UI's login are not in it.

`restore` keeps both when a name is taken. `--conflict skip` leaves yours, and `--conflict replace` takes the backup's and keeps yours in `old_configs`. The working folder and the paths of programs are left empty, as they may be others on this machine.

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

- **Problems** stop a run: a tracker with no NFO template or with uploads disabled, a template that no longer exists, an image host switched on without its credentials, a tool set to a file that is not there, a [folder to send releases to](../getting-started/seeding-elsewhere.md) that cannot be reached, a preset naming a tracker or image host that does not exist.
- **Warnings** may be deliberate: a tracker credential left empty, or FFmpeg not being set (so no screenshots can be generated).

It checks the trackers your presets name and every tracker with a credential filled in. Name others with `--trackers A,B`. It exits with `1` when there is a problem, so it can gate a script.

Profiles are read from the same data folder the web UI uses. To use another one, give `--data-dir` before the command, or run a portable release; see [Where Your Settings Are Kept](../getting-started/install.md#where-your-settings-are-kept).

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

| Code   | Tracker    | Code            | Tracker        |
| ------ | ---------- | --------------- | -------------- |
| `ANT`  | Anthelion  | `OE`            | OnlyEncodes    |
| `ATH`  | Aither     | `PTP`           | PassThePopcorn |
| `BHD`  | BeyondHD   | `RFX` (or `RF`) | ReelFliX       |
| `BLU`  | Blutopia   | `SHRI`          | ShareIsland    |
| `DP`   | DarkPeers  | `SP`            | SeedPool       |
| `FNP`  | FearNoPeer | `SPD`           | SpeedApp       |
| `HDB`  | HDBits     | `TL`            | TorrentLeech   |
| `HUNO` | HUNO       | `ULCX`          | UploadCX       |
| `LST`  | LST        | `UTP`           | UTP            |
|        |            | `YUS`           | Yu-scene       |

Before any work starts, the run checks everything it can without reading the release: that the trackers exist, are enabled and have an NFO template, and that `--image-host` and `--screenshot-dir` are usable. An unattended run also checks that every prompt token the templates ask for has a `--token`. Every problem found is reported at once, and nothing is renamed, generated or uploaded.

| Option | What it does |
| --- | --- |
| `--tmdb-id`, `--imdb-id`, `--tvdb-id`, `--mal-id` | Identify the release instead of searching for it. An IMDb ID alone is looked up on TMDB; with `--tmdb-id` both are used as given |
| `--year YEAR` | The year to use instead of TMDB's |
| `--season`, `--episode` | Numbering for a single file whose name has none |
| `--rename` / `--no-rename` | Rename the files (and confirm the rename), or keep their names |
| `--filename-token TEMPLATE` | Rename with this template instead of the profile's |
| `--override NAME=VALUE` | Force a file/title token's value (repeatable) |
| `--token NAME=VALUE` | Answer an NFO template's prompt token (repeatable) |
| `--screenshots N` / `--screenshot-dir DIR` / `--no-screenshots` | Generate N, use existing images, or none |
| `--release-notes TEXT` | Notes for the `release_notes` token of its NFOs; `@FILE` reads them from a file |
| `--encode-log FILE` | The encode's log, for the `encode_logs` token: a log with x264 or x265's closing statistics, or a VideoForge job record. Without it, VideoForge's record of the file is used when there is one |
| `--image-host NAME` | Upload every tracker's screenshots here, e.g. `Pixhost` (`Disabled` for none) |
| `--fill-request TRACKER=REQUEST` | The request on a tracker's site that the upload fills, by its number or its page's address, e.g. `ANT=123` (repeatable; Anthelion only for now) |
| `--source FILE` | The source the release was encoded from: screenshots become source/encode comparisons |
| `--script FILE` | The encode's script, for the comparison's crop and resize (needs `--source`) |
| `--review-screenshots` | Pick the screenshots from a review page instead of automatically |
| `--skip-dupe-check` | Upload without checking the trackers for duplicates |
| `--review` / `--no-review` | Show each tracker's title, NFO and possible duplicates, and wait for a yes, before anything is sent (see [Reviewing an upload](#reviewing-an-upload)) |
| `--no-inject` | Do not hand the torrent to any torrent client |
| `--dry-run` | Work everything out and report it; rename, generate and upload nothing |
| `--answer ID=VALUE` | Answer a question in advance (see [Questions](#questions)) |
| `--plugin-opt KEY=VALUE` | A setting for the profile's input plugin (repeatable; see [Input plugins](#input-plugins)) |

Without `--image-host`, each tracker uses the image host it last used, or the profile's when there is just one. A tracker with neither uploads no screenshots, and the run says so.

Screenshots are generated, then chosen automatically: evenly spaced frames, up to the profile's maximum, with each source/encode comparison pair kept together. If the profile's screenshot count (or `--screenshots N`) is below its minimum, the minimum is generated instead.

With `--source`, the screenshots are comparisons of the release's first file against that source, using the profile's comparison mode (an advanced comparison needs FrameForge). FrameForge checks the sync; if it cannot confirm it, the run asks (`screenshots:sync`) and points at the sync images. A full disc is never compared.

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

Before making screenshots, a reviewed run looks for duplicates and banned groups. When every tracker may already have the release or bans its group, it asks whether to go on (`dupes_found`), so none are made for nothing.

Each tracker's `banned_groups` in the profile lists the groups it does not take, e.g. `banned_groups = ["ABC", "XYZ*"]`. A release by one starts left out in a review. Without a review it is a question for that tracker, `banned_group:HUNO`, and an unattended run stops there unless it was answered.

A job whose state is `draft` was started through the web UI's server and is worked on and uploaded there; `jobs resume` refuses it.

A reviewed run that stops or fails before it reaches a tracker is reviewed again when it is resumed in the web UI or at a terminal, with the changes made to its NFOs. An unattended run with `--review` is refused before it starts, unless `--answer overview=...` is given.

### Input plugins

A profile can hand its input to a plugin: the **Input** plugin in Settings → Plugins. The plugin then reads PATH its own way, asks what it needs to know as [questions](#questions), and gathers the release's files. Its questions have ids starting `plugin:`, e.g. `plugin:myplugin:version`, and are answered like any other.

`--plugin-opt KEY=VALUE` gives the plugin a setting, such as a folder to read from; the plugin's own documentation lists its keys. Presets can set them as a `plugin_options` table. Never pass a password or API key this way: the shell keeps a history and the job keeps its options. A plugin asks for a secret as a question instead, and the answer is never written into a job, so a resumed run asks for it again.

A run is refused before it starts when the profile's input plugin is not loaded, or prepares no input. Choose another, or none, in the profile's settings.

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

On your own computer `O` opens it in the browser. Over SSH, or with no display, it serves the page's folder instead, read-only and on the server's own loopback address (`127.0.0.1`) only, until the question is answered, and shows the address and the tunnel that reaches it:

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

A film that TMDB lists no genres for needs some on Anthelion, so a run that goes there asks for them (`genres`). An unattended run stops at it unless it is given `--answer genres=drama,comedy`.

### When an upload fails

An interactive run also asks when something goes wrong during the upload, once its automatic retries are spent:

| Question | When | Answers |
| --- | --- | --- |
| `upload_retry` | A tracker's upload failed, or its torrent could not be added to your client | try again, skip this tracker, or stop |
| `image_retry` | Screenshots did not reach their image host | send the missing ones again, wait longer for the host, send them all to another host, or stop |
| `two_factor` | PassThePopcorn wants a two-factor code: no TOTP secret is set, or its code was refused | the code, or nothing to give up |
| `trump` | The release's slot on Anthelion is taken, and your class there (Guru and above) may replace what is in it | that yours is a trump, with a reason if you like, or that it is not |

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

A job is named by its id, or any unambiguous start of it. `jobs resume JOB --answer ID=VALUE` resumes a waiting or failed job with any answers. The profile is checked again first, since it may have changed since the job was saved; if it can no longer do what is left, the job is left as it was, to resume once the profile is fixed. A finished run is archived, so trackers can be added to it later from the web UI. So is a run that failed after a tracker had the release: it cannot be resumed from the command line, since that could upload the release twice, but the remaining trackers can be added from the web UI.

`nfoforge jobs delete JOB` deletes a saved job, after asking (`--yes` does not ask). The release's own files stay. While the web UI runs, a draft is deleted there.

### Clearing the Working Folder

`nfoforge clear` shows what screenshots, torrents and NFOs older than 30 days take up, and `nfoforge clear --apply` deletes them. `--older-than DAYS` changes the age, and `--finished` takes finished releases too, which can then not be sent to more trackers. What a release that is not finished needs is always kept.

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

## Plugins

`nfoforge plugins` installs, updates and removes plugins, from a ZIP or a [plugin repository](../plugins/repositories.md#on-the-command-line).

## Claims

`nfoforge claims` lists your active claims and the open requests on your group's [Enc0re sites](../web-ui/web-ui.md#your-groups-claims), which are set up in the web UI. When somebody else has claimed a release, `nfoforge upload` asks before it uploads; answer in advance with `--answer claimed:NAME=yes`, where `NAME` is the site's name in Settings.

## Searching

```bash
nfoforge search PATH [--query "The Movie 2024"]
```

Lists TMDB's results for the release, marking the one an upload would take.

## The Web UI

```bash
nfoforge serve [--host ADDRESS] [--port PORT] [--allow-host NAME] [--allow-origin ORIGIN] [--open] [--tray [--no-open]]
```

Serves the [web UI](../web-ui/web-ui.md), on `http://127.0.0.1:8766` unless told otherwise.

| Option | Variable | Does |
| --- | --- | --- |
| `--host` | `NFOFORGE_HOST` | The address to listen on. `0.0.0.0` is every address |
| `--port` | `NFOFORGE_PORT` | The port |
| `--allow-host` | `NFOFORGE_ALLOW_HOST` | A host name the page may be opened by (an address needs none). Repeat the option, or separate names with commas in the variable |
| `--allow-origin` | `NFOFORGE_ALLOW_ORIGIN` | A proxy's address, when it rewrites the host, e.g. `https://nfoforge.example.com`. Repeat the option, or separate them with commas in the variable |
| `--open` |  | Opens the page in a browser |
| `--tray` |  | Runs behind a [tray icon](../web-ui/web-ui.md#the-tray-icon) and opens the page; `--no-open` leaves that out |

One server runs per data folder: a second one says where the first is, and with `--tray` opens its page.

From a source checkout this needs the `server` extra (`uv sync --extra server`, and `--extra tray` for the icon) and a build of the page (`npm ci` and `npm run build` in `web/`).

## Completing Commands with Tab

`nfoforge completion SHELL` prints a script for `bash`, `zsh`, `fish` or `powershell`:

```sh
nfoforge completion bash > ~/.local/share/bash-completion/completions/nfoforge
nfoforge completion zsh >> ~/.zshrc
nfoforge completion fish > ~/.config/fish/completions/nfoforge.fish
nfoforge completion powershell >> $PROFILE
```

Do it again after an update that adds commands.

## Environment Variables

The options that go before the command can be set once, for a container or a scheduled run:

| Option | Variable |
| --- | --- |
| `--config` | `NFOFORGE_CONFIG` |
| `--data-dir` | `NFOFORGE_DATA_DIR` (from source and in Docker; the packaged Windows release ignores it) |
| `--review-port` | `NFOFORGE_REVIEW_PORT` |
| `--no-input` | `NFOFORGE_NO_INPUT` |
| `--plain` | `NFOFORGE_PLAIN` |
| `--quiet` | `NFOFORGE_QUIET` |

The last three take `true` or `false`. An option on the command line wins over its variable. Those of `serve` are listed [above](#the-web-ui). What belongs to one release, such as its IDs, is only an option.

## Exit codes

| Code | Meaning                                                      |
| ---- | ------------------------------------------------------------ |
| 0    | Done                                                         |
| 1    | Failed                                                       |
| 2    | The command line was wrong                                   |
| 3    | Stopped at a question nobody answered; nothing was published |
| 4    | Saved as a job waiting for input                             |
| 5    | Finished, but at least one tracker did not upload            |
