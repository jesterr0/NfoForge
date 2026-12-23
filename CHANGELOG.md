# Changelog

## [Unreleased]

### Added

- **Plugins can have buttons of their own** on their row in Settings → Plugins, for what belongs to no release, such as signing out (`PluginAction`, see the plugin documentation).
- **Web UI: what a setting needs is said beside it.** The HDBits session cookie, SpeedApp's token, each torrent client's address, login and save path, and more have an explanation under them. Fields that a torrent client does not use are no longer shown.
- **Web UI: Settings → About** has the version, links to the documentation and the source, and the credits to TMDB and TheTVDB.
- **A release's MyAnimeList ID can be set.** Next to the IMDb and TVDB IDs on a release's page, as the number or the page's address, and with `--mal-id` on the command line. It takes the place of what AniList says.
- **Web UI: how alike episode titles have to be.** **Match by episode title**, under a series' episodes, makes the matching of files without episode numbers stricter or looser, or turns it off.
- **Web UI: tokens for one release.** **Tokens for this release**, under the names on a release's page, gives tokens a value whatever the files say, and the file names another template, for that release only.
- **More than one profile.** **Settings → Profiles** makes, copies, opens and deletes profiles, and so do `nfoforge config new` and `nfoforge config delete`. A copy has every setting and credential but the folder for new releases. The file of a deleted profile is kept in `old_configs`.
- **Web UI: test a torrent client.** Each client in **Settings → Torrent clients** has a **Test** button that logs in with what is on the form, saved or not, and says why it did not work. A saved password is sent only to the address it was saved with.
- **Web UI: a log you can follow.** The log of an upload is always in view instead of folding shut by itself. Each line has its time, warnings and errors stand out, and a long error is one line with the rest under **Details**. It follows the newest line until you scroll up; **Latest** goes back there, and **Copy** takes all of it.
- **Web UI: the pinned bar leads down the release's page.** It has a link to each section, with how much there is to check in it (**11 to check**), and it is smaller, so it no longer covers what the Tab key reaches. The audio check, saving as a preset and deleting the draft are under **More**. On a phone, **Approve** and **Upload** stay at the bottom of the screen. In dark mode the bar is lighter than the panels that scroll under it.
- **Web UI: every tracker of a release in sight.** The first tracker no longer opens by itself when there are more, so its NFO does not push the others, or its own name, out of view. **NFO and options** is a line of its own that says which template and how many screenshots the tracker gets, and the tracker's name stays at the top while you read. The trackers you can add line up in equal columns.
- **Web UI: stop an upload.** **Stop the upload** finishes the tracker it is at and leaves the rest. Saved jobs that upload stop between trackers too.
- **Web UI: cancel an upload at once.** **Cancel now**, next to **Stop the upload**, asks whether you mean it, then kills the hashing or screenshot program that is running, drops image uploads and sends nothing more to a tracker. A tracker that was just sent the release gets five seconds to answer; after that its row says to check there. One that already took it is still added to your torrent client.
- **Web UI: from one release to the next.** **Next release** on a release's page, and after an upload, goes to the next draft that waits. The Releases page says which drafts are ready and which need you. More releases can be started while one uploads: the Upload page no longer shows the upload in place of its form. **Upload** pressed meanwhile has a release wait for its turn instead of being refused.
- **Web UI: titles with the same name and year are told apart.** The question shows each one's poster, plot, original title and TMDB page, and no longer has the first one ticked. The command line adds the original title and the TMDB number.
- **Web UI: more keyboard shortcuts.** `A` approves a release, `Ctrl+Enter` uploads it and `N` goes to the next one. **Help** in the side menu opens the documentation.
- **Errors in plain words.** An error is shown without the name of its class; the log has the details. An upload that fails says why once.
- **Web UI: a release's page that reads from top to bottom.** It has three sections instead of seven cards: Release, Presentation and Trackers. One box at the top shows what is being worked out, and asks there too, with the title search or the files without an episode right in it. It goes away once the release is ready. Names, screenshots, trackers and their dupes stay open; the rest is folded to one line that says what it holds. Each tracker's title, dupes and NFO are together, and several can be open at once. A later change no longer moves the page.
- **Fewer requests to TMDB, TVDB and AniList.** What they answer is kept in memory for an hour and shared by all releases, so choosing another title or adding the next episode of a show is quicker. **Refresh metadata** on the Match card asks them again.
- **Web UI: each encode beside its source.** When an input plugin says which source belongs to which encode, its question draws the two side by side with their lengths, frames, picture and size, and points out a pair that looks wrong. The plugin's checks are one mark for each file, with the details on hover, tap or focus. Plugins give it as `context["pairs"]`.
- **Web UI: compare frames, and pick another source.** **Compare frames** shows the same moment of an encode and its source, and steps through a season. **Wrong source?** swaps two episodes' sources or takes another file, and everything is checked again. Both also work when a plugin's checks fail, and after the files have moved. Plugins use `request.show_pairs` and `request.offer` for it.
- **Web UI: what a yes does to the files.** An input plugin's question says which folder they go to, how large they are, whether they are copied to another drive and whether there is room. Names says which folder they end up in.
- **Web UI: a quicker file browser.** Filter a folder by name, and sort it by name, date or size. To pick several releases, hold the left button and slide over them, Shift+click a range, or press Ctrl+A for all that is shown. The list scrolls by itself at its edge while you slide. The arrow keys, Enter and Backspace work too, and it opens in the folder you were last in.
- **Web UI: recent and pinned folders.** A menu in the file browser (Alt+R) has the folders you pinned and the last ten you picked from, the same in every browser.
- **Web UI: what is already in NfoForge is marked.** When you browse for a release to upload, those with a draft or a finished upload have a badge, and can be hidden.
- **Web UI: paste a list of paths** on the Upload page, one on each line, and each becomes a release. The quotes of "Copy as path" are left out.
- **Web UI: slide over the boxes on the Releases page** or Shift+click to pick several. The list scrolls by itself at its edge.
- **Web UI: clear out the Releases page.** Finished, failed and waiting releases can be ticked and deleted together, not only drafts, and **Delete finished** takes all finished ones at once. It lists what goes and asks first. The search takes several words and finds trackers too. The bar for what is picked stays at the bottom of the screen, so ticking a release no longer moves the list.
- **Web UI: Upload on each draft in the list.** It shows what goes out, to which trackers and with which image host, and uploads that one release once you confirm.
- **Web UI: the output name and trackers up front.** They stand at the top of a release's page, and stay in view while you scroll. Each tracker has a tick of its own under Trackers.
- **Web UI: a file browser for a plugin's questions.** A plugin can say that its question is for a file or folder (`context["path"]`), which is then picked from the server's folders.
- **Logs and a report in the web UI.** **Settings → Logs** shows and downloads the logs, and **Copy a report** puts together what is needed to look into a problem. Every credential in your profiles is taken out.
- **Clearing the working folder.** **Settings → Backup and storage** and `nfoforge clear` show what old screenshots, torrents and NFOs take up and delete them, and finished releases if you ask. What an unfinished release needs is kept.
- **Backup and restore.** **Settings → Backup and storage**, `nfoforge config backup` and `nfoforge config restore` keep every profile and NFO template in a ZIP, with or without credentials.
- **API key.** A script or torrent client can start a draft over HTTP with a key from **Settings → Login**. It can do nothing else, and the draft waits for you.
- **A warning when no login is set** and other devices can reach the web UI.
- **Command line: `config get`, `config set` and `jobs delete`,** and `nfoforge completion` for completing commands with Tab in bash, zsh, fish and PowerShell.
- **Your group's claims.** With your group's Enc0re site under **Settings → Enc0re**, a release's page says who has claimed it and has a button to claim it. An upload asks first when somebody else has (`claimed`), and can claim what you upload by itself. The new **Claims** page and `nfoforge claims` list your claims and the open requests. Takes Enc0re 0.5.0.
- **Plugins from an Enc0re site.** A group's site can be a plugin repository for its members, each with a token of their own that can be revoked. See [Plugin Repositories](docs/view/plugins/repositories.md#on-an-enc0re-site).
- **Plugin updates are pointed out.** The side menu says when a plugin has a newer version in its repository, looked up once a day while the page is open. **Refresh**, now at the top of **Available**, looks right away. Nothing is installed by itself.
- **More options as environment variables.** `NFOFORGE_ALLOW_ORIGIN` for `nfoforge serve`, and `NFOFORGE_CONFIG`, `NFOFORGE_REVIEW_PORT`, `NFOFORGE_NO_INPUT`, `NFOFORGE_PLAIN` and `NFOFORGE_QUIET` for every command. An option on the command line wins.
- **Groups a tracker does not take.** Each tracker in Settings has a list of them, empty until you fill it in. A release by one is left out for that tracker until you tick it, and a run without a review asks (`banned_group`). `*` stands for any text.
- **Look twice: a pack's files and a movie's length.** The release page and the log point out a special or another season's file in a pack, episodes missing from the middle of a season, and a movie that is much longer or shorter than TMDB lists it, which is how a longer cut without its edition shows. None of these stops anything.
- **Updates from the page and the tray.** NfoForge says when a newer version is out and what is new in it. The Windows release with the tray icon also installs it: it downloads the release, compares it with GitHub's checksum, tries it, and starts again in the new version. When a file is in use, the version you had is put back. **Look for new versions** in Settings turns the check off.
- **Docker image.** It has the library that the newer MediaInfo needs, and its build now checks that MediaInfo works.
- **Check the audio.** A button on a release's page draws the frequencies of an audio track, from five minutes in the middle of the file. A lossless track made from a lossy one usually shows a hard edge. The picture is only for you, unless a template asks for it.
- **Compare NFOs.** On a release's Review card, **Compare** shows line by line how an NFO differs from the one the template made, or from the one another tracker gets.
- **Change several releases at once.** Tick drafts on the Releases page to give them the same trackers or release notes, approve them, or delete them. The list also shows each release's file name now, so two versions of one movie can be told apart.
- **NFO templates in plugin repositories.** A repository can hold templates too. **From a repository** in the template settings shows their text before you add one; it is yours to change from then on. `nfoforge plugins index` takes those in the folder's `templates` folder.
- **Audio and HDR graphs in the NFO.** The tokens `{{ audio_spectrum }}`, `{{ dv_graph }}` and `{{ hdr10plus_graph }}` put a picture of the first audio track's frequencies, or of how bright Dolby Vision or HDR10+ makes each frame, in an NFO. They are only made and uploaded when a tracker's template has the token. The HDR ones use dovi_tool and hdr10plus_tool, which are in the Windows release of the web UI and in the Docker image.
- **Radarr, Sonarr and Scryer.** With their address and API key in Settings, as many of each as you have, a release that one of them has in its library gets its title and IDs from there instead of from a search. **Test** says whether they answer.
- **Hard links for seeding.** Pick a folder for **Seed hard links from** in Settings, and a renamed release is seeded from there under its new names while your own files keep theirs. The links take no space; the folder has to be on the same drive or share.
- **qBittorrent: a check that it seeds.** After an upload NfoForge waits, at most two minutes, until qBittorrent has checked the files, and says when a torrent is not seeding and why: files not found, stopped, not complete or not there. **Check that it seeds** in the client's settings turns it off.
- **Scene releases.** With **Look scene releases up on srrDB** turned on in Settings, a file that has a scene release's name is pointed out, since many trackers want those unrenamed. It is off at first because it sends the name to srrdb.com.
- **Dolby Vision tokens**: `{dv_enhancement_layer}` (FEL or MEL), `{dv_layers}` (BL+FEL+RPU), `{dv_base_layer}` (what it is by itself: HDR10, HLG or SDR), `{dv_profile}` (7.6, 8.1, 5) and `{dv_cm_version}`. For NFOs also `{{ dv_target_displays }}`, `{{ hdr_format }}`, `{{ max_cll }}`, `{{ max_fall }}`, `{{ mastering_display_luminance }}` and `{{ mastering_display_primaries }}`.
- **Web UI: themes.** **Settings → Appearance** has eight color sets for the light and dark theme, an accent color of your own, pure black for OLED screens, the size of everything and how round the corners are. It is remembered in the browser.
- **Web UI: unsaved changes outlive a reload.** Settings and templates you changed and did not save are still there after the tab is reloaded or closed, so the browser no longer asks before you leave. Passwords and keys are not kept.
- **Plugin repositories.** Add the address of a plugin repository, and its plugins are installed and updated from **Settings → Plugins** in the web UI or with `nfoforge plugins`. None comes with NfoForge, and nothing is installed or updated by itself. Plugins can also be installed from a ZIP, turned off and removed there. Changes happen at the next start, which **Restart now** does from the page. `nfoforge plugins index` writes the file for a repository of your own.
- **Plugins: `name`, `version` and `api_version` in `nfoforge-plugin.toml`,** all optional, say what a plugin is before anything of it runs.
- **nfotokens: the token engine on its own.** What fills in names and NFO templates is now a package, in `packages/nfotokens`, that works without NfoForge, as a command and from Python. `nfotokens rename` names a file or a folder's files (it only shows the names until `--apply`, takes subtitles along, and has an `undo`), `render` fills in an NFO template, and `tokens` lists what is known about a file. Install it with `pip install nfotokens`.
- **Web UI, first step: `nfoforge serve`.** Serves NfoForge's new web UI, on `http://127.0.0.1:8766` by default (`--host`, `--port`, `--allow-host`, `--allow-origin`, `--open`; `NFOFORGE_HOST`, `NFOFORGE_PORT`, `NFOFORGE_ALLOW_HOST`). For now the page holds an optional login (off until set; "only away from home" skips it for this machine and the local network), and uploads stay on the command line. The web UI will replace the desktop app over time. Source installs need the new `server` extra and a build of `web/` (`npm ci`, `npm run build`).
- **Web UI: profiles, trackers, presets, jobs and search.** The web UI shows what the read-only commands do: a profile's check and where NfoForge keeps its files, its trackers (never a credential), its presets, its saved jobs with the question a waiting job stopped at, and what TMDB matches a release. With several profiles, a picker chooses which; a profile edited on disk is read again on the next page.
- **Web UI: uploads.** The new Upload page starts an upload from a path on the server, picked with a file browser, with a preset, trackers and the command line's options. The run's stages, progress and log show live, and its questions are answered on the page, the screenshot pick with the screenshots shown. The run lives in the server, so a closed tab finds it again, still waiting. Stopping at a question saves the job, and the Releases page answers a saved job's question and carries it on.
- **Web UI: editing a profile.** The Settings page edits the chosen profile, one section at a time or by finding a setting's name. Save writes only what changed, keeps the previous file in `old_configs`, and refuses a change that would stop the profile loading, with the reason. Credentials are never shown, only whether each is filled in. A profile that does not load opens there to be fixed, and a file saved elsewhere since the page read it is not overwritten.
- **Web UI: plugins.** Settings lists the profile's plugins, what each provides and is picked for, and why one did not load. It picks a plugin for each job from the loaded ones, instead of taking its id as text. When a plugin reads the release, the Upload page offers the plugin's own options, and says so up front when that plugin only works in the desktop app.
- **Web UI: four pages and a new layout.** The menu is now Upload, Releases, Presets and Settings. Releases holds the run going on and the saved jobs, with filters. The profile check, trackers, plugins and login are in Settings, and the TMDB search is on the Upload page, where choosing a result uses it. The side menu folds to icons and shows the run from every page; the tab's title follows its progress, and a message says when it has a question or ends. `?` lists the keyboard shortcuts. Old links still work.
- **Web UI: clearer settings.** Trackers go by their names, settings have plain names and a line of help where one is needed, files and folders are picked from the server's, and the trackers' upload order is dragged into place or moved with buttons instead of edited as JSON. Title clean-up rules, user tokens and Chevereto sites have forms of their own instead of JSON, and trackers are split into yours and those not set up. What only the desktop app uses is left out. Unsaved changes are kept while other pages are open.
- **Web UI: names shown as you change them.** The Movies and Series settings show the file name, title and folders each pattern makes from an example release, and Naming rules shows what the clean-up rules make of a title you type.
- **Web UI: NFO templates.** Templates are written in Settings, with tokens and blocks in color, unknown tokens underlined, a list of tokens to insert, and a preview filled in from an example movie or episode. A button gives the editor the whole window. They can be added, copied and deleted (the file is kept in `deleted` inside the templates folder), and given to trackers from the same page.
- **Command line and web UI: release notes.** `--release-notes TEXT` (or `@FILE`) and the Upload page give one release its notes, for the `release_notes` token of its NFOs. Only the desktop app could before.
- **Web UI and command line: review before uploading.** The web UI now stops before anything is sent and shows, for each tracker, its title, NFO, screenshots and possible dupes. NFOs can be edited there and trackers left out; screenshots go to the image host only after that. A tracker that may already have the release starts left out. Untick it on the Upload page, or set `review = false` in a preset, to upload straight away. The command line does the same with `--review`.
- **Web UI and command line: a reviewed upload renames its files last.** The review lists the new names and already uses them for the titles, NFOs and dupe checks, but the files keep their names until it is answered, so stopping there leaves them as they were. A name that is taken is reported before the review. Uploads without a review rename where they always did.
- **Web UI and command line: dupes are looked for before the screenshots** when the upload is to be reviewed. If every tracker may already have the release, the run asks whether to go on.
- **Web UI: a page per release.** Start on the Upload page now opens the release on a page of its own, where everything can be seen and changed before anything is sent: its TMDB match, episodes, names, screenshots, trackers, notes, and each tracker's title and NFO. Each value says where it came from, and one set by hand can go back. Parts that need you open by themselves, and a change works out again only what depends on it. A tracker can have its own image host and NFO template for one release, and release notes can be kept for reuse. Upload says what it will do, then shows how each tracker goes on the same page. If it fails before reaching a tracker, the page is there to change and try again, and the files can get their old names back. Releases being worked on are saved after every change and listed on the Releases page; the desktop app and `jobs resume` refuse them.
- **Web UI: series on the release page.** The Episodes card lists every file with its season, episodes and title, and each can be changed: a file can hold several episodes (`1-2` or `1,3`) or get a title of its own. The numbering (aired, DVD, absolute) is picked by what fits the files best, shown with how well each fits, and can be switched, as can how the episodes are named. Files with no episode, two files on one episode, and file names whose title belongs to another episode are pointed out, and TVDB's episodes can be searched on the page. On the Names card each episode has its own edition, repack, service and so on, one at a time or for all at once, so a pack can hold a single REPACK.
- **Web UI: the rest of the choices on the release page.** Pick another of TMDB's titles, or another playlist of a disc. Use your own screenshots from a folder or from links an image host gave you, also as source/encode comparisons. Set a comparison's crop by hand and move its source by some frames. Give the encode logs, and the folder qBittorrent finds the release in. The page now covers what the old one-go form did, so that form is gone; `nfoforge upload` still does it from the command line.
- **Web UI: approve now, upload later.** A release page has **Approve** next to Upload, and **Upload approved** on the Releases page sends the approved ones in order. Nobody is asked anything meanwhile: a release with a new possible dupe stays a draft that says so, and the next one goes. Changing a release takes its approval back.
- **User tokens say what they are for.** Each can have a description, shown wherever tokens are listed instead of "User Token".
- **Web UI: uploading without a review.** Turning off **Review each upload before it goes out** in Settings, or `review = false` in a preset, has a release upload by itself once it is worked out. One that may be a dupe, needs an answer or is changed on its page still waits.
- **Web UI: send an uploaded release to more trackers.** A finished release has **Send to more trackers**, which opens it again with only its trackers, notes and review. It goes out with the same torrent and screenshots, so its files may be gone, and never to a tracker that has it. An upload nobody could confirm is settled there too, and any saved release can be renamed or deleted.
- **Web UI: presets are made and changed on their page,** instead of by hand in the profile. **Save as a preset** on a release's page starts one from what was set there.
- **Web UI: start several releases at once.** Tick them in the file browser or add their paths; each opens as its own release.
- **Web UI: a folder for new releases.** Set **Folder for new releases** in Settings, and each release that appears there becomes a draft once it is copied in full, filled in from a preset if you pick one. They always wait for you and never upload by themselves.
- **Web UI: templates can be renamed,** and every profile and draft that uses one follows.
- **Web UI: a template's preview can use one of your drafts** instead of an example, and shows the NFO a tracker would get.
- **Command line and web UI: failures during the upload are asked about.** When a tracker's upload fails after its automatic retries, an interactive run asks whether to try again, skip that tracker or stop. When screenshots do not reach their image host, it offers to send them again, wait longer, or use another host, instead of failing the run. PassThePopcorn's two-factor code is asked for too. A retry that could upload the release twice says so and is never the one selected. Safe and unattended runs behave as before.
- **Windows: the web UI as a download.** `NfoForge-Web-<version>-windows.zip` runs from any folder with Python, FrameForge, bdinfo-rs, mkbrr, dovi_tool and hdr10plus_tool inside. FFmpeg is not: it is found on the `PATH`, or give its path in Settings, and FFprobe is found beside it. **NfoForge.exe** puts an icon in the tray and opens the page. The icon opens it again, lets other devices in, and quits, asking first during an upload. Started twice, it opens the page of the one running. Its settings are the desktop app's.
- **`nfoforge serve --tray`** does the same from a source checkout, with the new `tray` extra.
- **Web UI: set up from the page.** A first start, in Docker too, offers to make the first profile or bring settings over from an older NfoForge, and an update that has to upgrade profiles asks to. It took `nfoforge setup` before.
- **Web UI: notifications.** Put a Discord webhook, or any address that takes JSON, in **Webhook for notifications** in Settings, and NfoForge posts there when a release waits for your review, has a question, was uploaded or failed. **Send a test notification** checks it. The address is a credential: it is never shown again or logged.
- **Web UI: an upload cut off by a restart can be opened again.** Its page lists the trackers it was being sent to. Tick the ones that have it, and it opens again for the others, to be looked over and uploaded as usual. Nothing is sent by itself.
- **Web UI: what plugins add to templates is in the template editor's token list,** functions and filters both, next to the tokens.
- **Plugins: `PluginDefinition.input_options`.** An input plugin can list the options its input preparer reads (`PluginOption`, `PluginOptionKind`), and the web UI draws a form from them. The plugin API stays at version 3, and existing plugins need no change.
- **Docker: the image serves the web UI.** With no command, the container now serves the web UI on port 8766 (it printed the help before); a command still runs the command line. `docker/compose.yaml` starts it with `docker compose up -d`, and the command line runs in the same container with `docker compose exec`.

### Changed

- **Files are read once.** What MediaInfo says about a file is kept in memory while the file stays the same, also after it was moved. Answering an input plugin's question no longer reads a whole season again, twice, which took half a minute from a network share. Plugins get it with `read_media_info` and `read_media_info_ahead`.
- **Web UI: a slow folder says that it is loading.** The file browser holds its controls back until it is there, and **Stop** stays in the folder before it.
- **Web UI: a box in a box has another colour,** so what belongs to what can be seen on a release's page.
- **Web UI: the title search closes** once the title was found by itself, or with **Keep** beside the one in use.
- **MediaInfo 26.12**, which tells FEL from MEL. It comes with NfoForge (`pymediainfo` 8.0.0, pinned), so there is nothing to install.
- **Web UI: tooltips and the message at a missing field** are in the page's own style instead of the browser's.
- **Names and NFOs are filled in much faster:** about 30 times in a test of every token. The list of tokens was put together again for each one.
- **`nfoforge serve` runs once per data folder.** A second one says where the first is, instead of both writing to the same drafts.
- **Profiles move to schema 15** for the two above. A profile is upgraded when it is opened, after a copy is put in `old_configs`; an older NfoForge refuses an upgraded one.
- **Web UI: the trackers ticked for a new upload** are the ones ticked for new uploads in Settings, as in the desktop app. With none ticked there, all that are set up.
- **NFO templates run in Jinja's sandbox.** A template can use its tokens, filters and blocks as before, but can no longer reach into Python's internals, now that templates can be edited from a browser.
- **Web UI:** the example names in the Movies and Series settings come up in about half the time.
- **Web UI:** Settings opens faster, and changing between its sections no longer reads everything again.
- **Web UI:** the trackers ticked or unticked on a release's page stay that way after a reload, until its duplicate check finds something else.
- **Web UI:** colored badges, warnings and hovered buttons are easier to read in the light theme.
- **Web UI:** warnings in the light theme are a dark amber, so they are no longer taken for the orange of links and buttons.
- Supports .so for linux plugins and .pyc for python byte code.

### Removed

- **The desktop app.** The [web UI](docs/view/web-ui/web-ui.md) takes its place, with the same settings, templates and saved releases. The `NfoForge-<version>-<system>` downloads, the `nfoforge-gui` command and the `gui` extra are gone with it. In a source checkout, run `uv sync` again.
- **Plugins: `PluginDefinition.wizard_page`.** A plugin that still gives one does not load: take the line out, and read the input with `input_preparer`. `nfoforge.frontend` and the other names of the desktop app's modules cannot be imported any more either.
- **Settings only the desktop app had:** its theme, scaling and window title, the overview prompt, uploading without asking when no duplicate is found, and the prompts of the template sandbox. A profile that has them still loads.
- **Moving the data folder from Settings.** A folder moved that way is still used; see [Moving Your Data for Good](docs/view/getting-started/install.md#moving-your-data-for-good).

### Fixed

- **Screenshots are not uploaded twice.** After an upload that failed, changing a setting or reading the release again sent all of them to the image host once more. Pictures that are online already keep their links; only new ones are sent.
- **A wrong announce URL is found before anything is sent.** It was noticed after the screenshots were uploaded and the torrent was made. The release's page and `nfoforge config check` now say so at once.
- **Old logs are removed again.** **Log files to keep** did nothing since the desktop app was removed. The web UI and every command now go by it as they start, and with several profiles the highest number counts. The logs written to last are kept, along with the rest of a log that was split for its size.
- **The log level is used again.** It did nothing since the desktop app was removed, and everything was logged. A change in the web UI counts right away. The web UI has one log for all profiles, so the profile that asks for the most detail decides.
- **A claim taken off a whole pack stayed on its episodes.** Turning off HYBRID, or changing anything else that every file name has, now changes the episodes' new names too. What is set for one episode still wins.
- **Web UI: a progress bar without a known end looked stuck** at a third. It moves now.
- **Web UI: trackers can be taken off a release right away,** not only once they were checked for dupes.
- **Web UI: "Rename the files" no longer looks turned off** before the profile's own setting is known.
- **Web UI: spinners no longer flicker** when the system asks for less motion. They turn slowly.
- **Undoing a rename when a plugin reads the release.** After a failed upload, giving the files their old names back also changed the draft's path to the folder the plugin had moved them to, where it then found nothing. The path you gave stays now.
- **A plugin's MediaInfo is no longer lost when a release is saved.** A file that a plugin read twice came back without the second reading, so an NFO that needed it could fail at the upload.
- **Screenshots left out because no image host was remembered.** Only the desktop app remembered the host a tracker used last, so a release from the web UI or the command line went without screenshots, or failed when a plugin needs them. A tracker now gets the profile's image host when there is just one, the web UI remembers the one you pick, and a release's page says when a tracker has none, also when its NFO could not be made.
- **An announce URL is no longer needed where the tracker puts in its own:** the UNIT3D trackers, HDBits and SpeedApp, whose torrent is downloaded again after the upload. Without one they counted as not set up and were hidden.
- **Go in the file browser** no longer sends the form behind it.
- **Ctrl+C stops `nfoforge serve` right away** when a release's page is open. It waited five seconds and then showed an error; quitting from the tray and restarting waited as well.
- **Blu-ray DDP with a Dolby Digital core** (1280 kb/s) is E-AC-3 in the media summary instead of AC-3, and `DDP Atmos` instead of `DD` when it has Atmos ([#214](https://github.com/jesterr0/NfoForge/issues/214)).
- **Compiled plugins install on Linux and in the Docker image.** A plugin built as a `.so` is loaded there, but the installer looked only for `.py` and `.pyd`, so it refused it before the first start. It now goes by the running machine's own module endings.
- **Audio language tokens** name the languages in the order of the tracks. Before, `{audio_language_all_iso_639_1}` and the like could say `JA+EN` one time and `EN+JA` the next.
- **`{audio_format_info}` gave the number of channels** instead of the format's full name, such as "Audio Coding 3". `{audio_channel_s}` has the channels.
- **`{shared_with_html}` left its link open,** without the last `>`.
- **Command line and web UI: a run no longer needs a TMDB key in the profile.** NfoForge comes with one, and the search used it, but the check before a run (and `config check`) refused any profile that left its own key blank, as a new one does.
- **PassThePopcorn: two-factor login with no TOTP secret.** The upload failed with "Missing TOTP" instead of asking for a code, in the desktop app too.
- **Command line and web UI: an episode given by hand keeps its title.** A file whose episode was answered at the question got the numbers but not TVDB's title, so names and NFOs left it out. Two files with the same name in different season folders can now both be answered; the question shows them with their folder.
- **Command line and web UI: a pack's source rules out what its episodes cannot be.** REMUX on a web pack, or a streaming service on a disc one, was dropped from the pack but still went into an episode's new name when its file name had it. The desktop app already left it out.
- **Retrying an upload that may have reached the tracker.** If the retry then failed for another reason, the tracker was marked safe to upload to again, though the first attempt may have landed. It now stays marked as possibly uploaded.
- **Screenshots of a short video, and the last screenshot of any video.** Each screenshot's time had up to 10 seconds of random offset added after the frames were spread out, so the last one always fell past the end of the trimmed range, and on a clip shorter than the offset every one fell past the end of the file. FFmpeg writes nothing there and still reports success, so NfoForge counted screenshots it never had: a 3-second clip gave none, and a headless run then asked to pick from zero screenshots, a question nothing could answer. The offset now stays inside the range (at most half the gap between two screenshots), a frame counts only once its image is on disk, and a run with no screenshots stops with an error naming the folder. Comparisons keep the source and encode on the same frames.
- **Windows: a job or profile is saved even while something reads it.** Listing the saved jobs, or a virus scanner, at the wrong moment made the save fail with an access error. A job being saved could likewise be missing from the list for a moment. Both now wait and try again.
- **A release uploaded from the web UI, or by a run that was saved first, keeps its torrent.** It was archived without one, so the desktop app could not add trackers to it.
- **Web UI:** an episode typed for one file is no longer lost when the one typed before it is saved.

## [2.0.1] - 2026-12-21

### Added

- **Docker image for the command line.** `ghcr.io/jesterr0/nfoforge` runs the command line on a server with no desktop (Unraid, a seedbox, a NAS), with FFmpeg, FFprobe, FrameForge 3, bdinfo-rs, mkbrr, dovi_tool and hdr10plus_tool inside, so a new profile finds them all. Profiles and everything else NfoForge keeps go in `/config`; `PUID`/`PGID` choose who owns what it writes. See the Docker page of the docs.
- **Command line: `NFOFORGE_REVIEW_HOST`.** The screenshot review page is served on this address instead of `127.0.0.1`. The image sets it to `0.0.0.0` so a published port reaches the page; with it set, a port already in use is an error rather than a move to another port nobody published.
- **Command line: short tracker codes.** `--trackers`, `config check --trackers` and a preset's `trackers` take each tracker's short code, e.g. `--trackers TL,BHD,RFX`, as well as its full name. An unknown tracker is reported with every code and name it could have been.
- **Command line: `config edit`.** Opens the profile in your editor (`$VISUAL`, `$EDITOR`, or Notepad / nano / vim), then loads it the way a run would. A profile that loads is checked with `config check`, and the original is kept in `old_configs`; one that does not shows why, and you edit it again, restore the original, or keep it.
- **Command line: `trackers` and `presets`.** `nfoforge trackers` lists the profile's trackers in its order, with each one's code, whether uploads are on, whether its credentials are filled in and its NFO template. `nfoforge presets` lists each preset and only the settings it gives. Neither prints a credential.

### Changed

- **Profiles spell their choices by name.** A setting with a fixed set of choices is written as its name, with the choices in a comment beside it: `crop_mode = "AUTO" # one of: DISABLED, AUTO, MANUAL` instead of `crop_mode = 2`. The template flags are written `true`/`false` instead of `1`/`0`. Names are read without regard to case, the desktop app's labels work too, and a name that is not a choice stops the profile loading with a message naming the setting and its choices. Profiles move to schema 14 the first time NfoForge opens them (the command line asks for `nfoforge setup`), keeping the old copy in `old_configs`; an older NfoForge refuses a schema 14 profile as too new.

## [2.0.0] - 2026-12-20

### Breaking

- **Plugins must use plugin API 3.** NfoForge loads only plugins built for API 3 and refuses the rest outright. Update each plugin to a release made for NfoForge 2.0.0 (one that sets `api_version=3`).
- **FrameForge 3.0 or newer is required** for advanced comparisons. FrameForge 1.x and 2.x (the VapourSynth versions) are no longer supported. Install FrameForge 3, which needs only the FFmpeg and FFprobe set in Settings → Dependencies.

### Added

- **FrameForge 3.0 support.** FrameForge 3.0 reads video with FFmpeg instead of VapourSynth, so there is nothing to install beside it and nothing is indexed. NfoForge hands it the FFmpeg and FFprobe set in Settings → Dependencies.
- **Command line: comparison screenshots.** `--source FILE` (and optionally `--script FILE`) makes the screenshots source/encode comparisons. Until now the command line could only generate plain screenshots.
- **Command line: input plugins.** A plugin can now do its wizard input page's work on the command line, through a new input preparer. Its questions are asked, saved and answered like the built-in ones (`plugin:...` ids), and a safe-mode run that stops at one is kept as a job, even though no file has been read yet, and `--plugin-opt KEY=VALUE` (or a preset's `plugin_options`) gives it settings. A profile whose input plugin has only a desktop page is now refused before the run starts, instead of silently skipping the plugin.
- **Command line:** every question takes one form of answer (yes/no, a choice, fields, a value per row, screenshot numbers...), which `jobs show` names. An answer that does not fit is refused at its question, saying why, instead of being misread; `jobs answer` refuses it before resuming. A path pasted with quotes around it (Windows' Copy as path) is taken without them.
- **Plugins:** the plugin API is now version 3: `PluginDefinition.input_preparer`, `InputPrepareRequest`, `PluginInputError`, and plugin questions (`DecisionKind.PLUGIN`, `DecisionShape`). Plugins that set `api_version=2` explicitly need to move to 3.
- **Command line: a full-screen interface.** An interactive run at a terminal now shows its stages, progress and log on one screen, and asks each question as a form: buttons for yes/no, a list for a choice, tick boxes, masked fields for secrets, a picker per row for a mapping, and a numbered list of the screenshots to tick, with the review page a key away. It works over SSH, in tmux and at 80x24. `jobs answer JOB` with no answer asks there too and carries the run on. `--plain` keeps the line-by-line prompts. Source installs need the new `tui` extra. Over SSH, `O` at the screenshot pick serves the review page on the server's loopback address and names the `ssh -L` tunnel to open it through (`--review-port` sets the port). An interactive `--dry-run` with `--review-screenshots` now generates the screenshots and asks for the pick, so it can be tried without uploading anything.
- **Command line: review screenshots.** `--review-screenshots` writes a `review.html` page beside the images, where you pick which to use (with a full-size viewer that flips between source and encode), then answer the waiting job with the numbers, or `auto`. Presets can set `review_screenshots`.

### Changed

- **Command line:** the two screenshot questions now have their own ids, `screenshots:sync` and `screenshots:count`, so answering one no longer answers the other. A job waiting on the old `screenshots` id asks again under the new one when resumed.
- **Command line:** a screenshot count below the profile's minimum is raised to the minimum, instead of always ending at the "not enough screenshots" question.

### Fixed

- **Command line:** resuming a job that stopped at a screenshot question no longer generates the screenshots again. It used to replace the images the question was about, so the comparison whose sync you had checked was not the one uploaded.

### Removed

- **FrameForge 1.x and 2.x are no longer supported.** Advanced comparisons need FrameForge 3.0 or newer; an older one stops the run with a message naming the version found.
- The **Image Indexer** and **Image Plugin** settings (Settings → Screenshots). They only applied to the VapourSynth versions of FrameForge, and are dropped from the config the next time settings are saved.
- NfoForge's FrameForge index cache. Clean up still removes a `frameforge_indexes` folder left in the working directory.

## [1.4.7] - 2026-12-15

### Added

- **Auto Upload When No Dupes Found** (Settings → General, off by default). When the dupe check finds nothing and every tracker was checked successfully, processing goes straight on to generating and uploading, so you don't have to press Process a second time. If any dupes are found or any tracker check fails, it still stops and waits for you.

### Fixed

- Settings → General → **Reset** now restores **Prompt for Overview** to its default. It used to put back your current saved value, so the reset did nothing for that setting.
- Image uploads (ImgBB, Pixhost and other aiohttp hosts) failing with `CERTIFICATE_VERIFY_FAILED: certificate has expired` on machines whose certificate store is out of date. TLS is now verified by the operating system (via `truststore`) for every connection, the same way the browser does.

## [1.4.6] - 2026-12-13

### Added

- Support for SpeedApp tracker.

## [1.4.5] - 2026-12-05

### Fixed

- FrameForge 2 now uses the **Image Indexer** setting for both the source and the encode. With L-SMASH selected, FrameForge automatically reuses compatible `.lwi` indexes created by VideoForge's FrameForge plugin.

## [1.4.4] - 2026-11-28

### Added

- **Check an auto-accepted comparison before it is used.** When auto-accept comparisons picks the images, a window now shows the pairs it picked (click one to see it full size). **Use these images** continues as before. **Regenerate and pick** generates the full set again and opens the Image Viewer. Closing the window uses nothing. Auto-accept picks frames without looking at what is in them, so this is the place to catch, say, a frame with nudity. The window and the full-size view both have a maximize button, and the pictures grow to fill a larger window.
- **Review images** checkbox next to Generate: opens the Image Viewer for that run even with auto-accept on. It resets after the run, and the setting is not changed.
- **Skip renaming for this run** checkbox on the Rename and Series Rename pages: files and folders keep their current names, and the choices on the page still feed the release titles and the NFO. It resets for each run, and the Rename Movies/Series setting is not changed.

### Changed

- With auto-accept on, the log says why the Image Viewer opened instead (for example, the configured FrameForge is older than 2.0, or the screenshot mode is not an advanced comparison).

## [1.4.3] - 2026-11-28

### Added

- **Auto-accept comparisons** (Settings -> Screenshots, on by default). An advanced comparison made with FrameForge 2.0 is used without opening the Image Viewer when FrameForge confirms the source and encode are in sync. Only the pairs that will be used are generated (the screenshot count, within the selection limits), and FrameForge picks sharp, still frames for them. If the sync cannot be confirmed, the Image Viewer opens with the sync images as before. Turn the setting off to review every comparison.
- The command line stops to ask (the `screenshots` question) when FrameForge cannot confirm a comparison's sync, instead of uploading it.
- FrameForge 2.0 support: its progress is read as structured events, so the progress bar follows each step and image. FrameForge 1.x keeps working as before.

### Fixed

- FrameForge 2.0 now finds the indexes VideoForge leaves next to the source and keeps its own index cache. NfoForge used to hand it an encode index of its own, which skipped both. NfoForge's private index cache is now only used with FrameForge 1.x.
- The FrameForge 1.x progress bar counts the frame-picking step for any screenshot count, not only 12.

## [1.4.2] - 2026-11-28

### Fixed

- Version string in application.

## [1.4.1] - 2026-11-27

### Added

- Plugins can enforce naming rules with the new `release_name_check` capability. Every enabled plugin's check runs when the rename is confirmed, before any file moves. A check can block the name, which keeps you on the Rename page, or warn, which asks whether to continue. The command line fails the run on a block, and asks a warning as the `release_name` question (`--answer release_name=yes`).

### Fixed

- Episode titles from TVDB now follow the TMDB Language setting. Anime such as Attack on Titan used to show Japanese episode names in the episode picker and in renamed files. Episodes TVDB has no translation for keep their original name.
- Uploading a folder to a UNIT3D tracker, BeyondHD or HDBits no longer fails with "An error occured while opening ... with libmediainfo". The upload read MediaInfo from the folder instead of the video inside it. ([#357](https://github.com/jesterr0/NfoForge/issues/357))
- PassThePopcorn now sends the video's container (MKV, MP4, MPG) when you upload a folder. It used to send Auto-detect, because the folder has no file extension.
- Long series now load every episode in the DVD, absolute and other alternate orderings. TVDB serves 500 episodes per page, and only the first page was read, so One Piece's absolute order stopped at episode 500.

## [1.4.0] - 2026-11-21

### Added

- **Full-disc uploads** are available for Blu-ray (including UHD) and DVD on supported trackers. NfoForge recognises each disc folder as a single release and suggests the main feature.
- Blu-ray discs are scanned with [bdinfo-rs](https://github.com/agentjp/bdinfo-rs) for their BDInfo report. Set its path under Settings -> Dependencies.
- `nfoforge upload --playlist ID` picks the playlist when a disc has more than one main candidate. An interactive run now asks instead of stopping.
- The Input page shows a disc's playlists (or a DVD's title sets) with the main feature pre-selected, and scans a Blu-ray with BDInfo before moving on.
- The new **Rename Disc Folder** option in the movie settings applies the generated name to the disc folder or `.iso` image. The option is off by default and preserves filenames inside the disc.
- Saved jobs keep a disc's details and reports.
- Discs are named as discs: "Movie 1990 1080p GBR Blu-ray AVC LPCM 2.0-Group" and "Movie 2001 PAL DVD9 DD 2.0-Group", with untouched codec names (AVC, not x264). Both templates are editable in the movie settings.
- The Rename page shows Region and Distributor for a disc, and hides options that never apply to one (Frame Size, Localization, Service, REMUX, HYBRID). The region is filled in when the folder name or disc label states it.
- New tokens: `{region}`, `{distributor}`, `{disc_size}`, `{dvd_standard}`, `{bdinfo_summary}`, `{bdinfo_full}`, `{dvd_ifo_mediainfo}`, `{dvd_vob_mediainfo}`.
- `nfoforge upload --region CODE --distributor NAME` for discs.
- Screenshots of a disc are spread across the whole feature, not just its first file. DVD screenshots are shown at their proper width.
- Trackers receive a disc as a full disc: the right type and size (BD25 to UHD 100, DVD5/DVD9), the BDInfo summary for a Blu-ray, and the IFO MediaInfo for a DVD.
- BeyondHD, LST, PassThePopcorn, ReelFliX and TorrentLeech support Blu-ray and DVD folder uploads. HDBits and Blutopia support Blu-ray folders. The tracker picker explains why unavailable options are greyed out.
- Dupe checks for a disc search by its folder name.
- A disc's Region and Distributor are sent to Blutopia, LST and ReelFliX. A distributor is found by name ("Arrow Video" is Arrow); one that is not listed is left out.
- The Distributor box on the Rename page suggests the names trackers know as you type.
- A Blu-ray with no CERTIFICATE folder is flagged on the Input page and in the CLI log, since some trackers refuse it.
- PassThePopcorn is the only tracker enabled for `.iso` uploads. NfoForge mounts the image read-only to read the disc, unmounts it when done, and uploads the image as a single file.

### Fixed

- A stray grey back arrow no longer shows in the top-left corner of the wizard.
- Working directory clean up was not working.

### Changed

- Updated several dependencies.
- **Breaking.** Full-disc uploads require a recognised Blu-ray or DVD folder or `.iso` image. Standalone media files with disc-like names, such as `.mkv` files containing `BluRay.AVC` in the filename, follow the regular upload path.

## [1.3.3] - 2026-11-09

### Added

- "MA" (Movies Anywhere) is now an option for `{streaming_service}` and the Rename pages' Service combo. It is not auto-detected from release names, since "MA" collides with DTS-HD MA.

### Fixed

- The "Ultimate" edition is now treated as a cut, so it is included in tracker titles that use `{cut}` (LST, Aither, BeyondHD). Previously it appeared in filenames but was dropped from those titles.

### Changed

- The "Ultimate" edition now normalizes to "Ultimate Cut" (matching "Ultimate", "Ultimate Edition" and "Ultimate Cut"). Filenames and titles that previously read "Ultimate" now read "Ultimate Cut".
- **ReelFliX release titles now come from your global title template**, as Blutopia's and TorrentLeech's do. ReelFliX's rule 4 states the title elements "do not need to be in a specific order, but every required element must be present and clearly readable", so no layout of its own is imposed any more: your movie title template supplies the elements, and it is that template's job to include the required ones -- name, year, resolution, source, audio codec, audio channels, video format, and the group tag, which their rules prefer blank over a `NOGROUP` placeholder and which the shipped default's optional tag form already gives. The spellings ReelFliX publishes are still imposed on whatever the template renders: `DD+` rather than `DDP`, `HDR10+`, `Hybrid`, `Dual-Audio`, no `Subbed`, `Director's Cut`, `Extended`, and `PQ10`. Consequences for every user:
  - Elements your template doesn't include no longer appear. The shipped default has no tokens for remux, dynamic range (HDR/DV), cut, frame size, hybrid, streaming service, or dual-audio/dub, so ReelFliX titles rendered from it now leave all of these out. Add the tokens to your movie title template to keep them.
  - Punctuation in the film's name now depends on your template. The shipped default's `{title_clean}` follows your `title_clean_rules`, which by default turn `Amelie's Cafe: Fire & Ice` into `Amelies Cafe Fire and Ice`. `{title_exact}` keeps colons and apostrophes, but periods are still removed, so `Dr. Strange` becomes `Dr Strange`.
  - DVD titles no longer drop the resolution, and DVD remuxes no longer drop the video codec. Both now render whenever your template includes them.
  - Remuxes no longer swap the video codec ahead of the audio. That ordering was borrowed from LST and Aither, whose rules do publish it; ReelFliX's own example runs `DTS-HD MA 5.1 x264`, audio first, and its rules allow either order. Every ReelFliX title now renders your template's order.
  - A title that renders empty falls back to the release name with a logged warning, as it does on the other trackers that render your template, instead of refusing the upload outright.
- Updated guessit, autoqpf, platformdirs, semver, deluge-web-client, niquests, and regex.

## [1.3.2] - 2026-11-04

### Fixed

- Bump version number.

## [1.3.0] - 2026-11-03

### Added

- **A command line.** `nfoforge upload PATH --trackers AITHER` runs a release from a path to its trackers without the desktop app: the same steps the wizard takes, reading the same config profiles (read-only, so it is safe alongside the app). Questions the wizard asks are asked at the terminal, or, with `--mode safe`, saved as a job to answer later with `nfoforge jobs answer`, or, with `--mode unattended`, stop the run naming the option that answers them in advance -- a run never guesses. Anything that can be checked before the work starts -- the trackers, their templates, the image host, the screenshot folder, the TMDB key, and, when unattended, the NFO prompt tokens -- is checked first, so a run never renames files or uploads screenshots only to be refused at the trackers. `nfoforge search PATH` shows what TMDB matches. Releases ship it as its own download, `nfoforge-cli`, with no Qt in it, so it runs on a server or in a container with no display or graphics libraries; unpack it into the desktop app's folder to share a portable data folder. From a source checkout, run it with `uv run nfoforge`. See [Command Line](https://jesterr0.github.io/NfoForge/view/cli/command-line.html).
- **The command line no longer needs the desktop app to have run first.** `nfoforge setup` does what the desktop app's first launch does: sets up the data folder (importing a previous installation if you want, with `--import-from PATH` or `--no-import` to answer without being asked), creates a profile, upgrades profiles written by an older NfoForge, and offers to update templates using renamed tokens. It is safe to run again, and the other commands say when it is needed. See [First-Time Setup](https://jesterr0.github.io/NfoForge/view/cli/command-line.html#first-time-setup).
- **`nfoforge config check` says whether a profile is ready to upload**, without uploading anything: every problem at once (missing TMDB key, trackers without templates, image hosts switched on without credentials, tools that are not there, presets naming things that do not exist), plus warnings for empty credentials. `nfoforge config path` prints where the data folder, profiles, templates and plugins are, for editing a profile by hand. See [Checking a Profile](https://jesterr0.github.io/NfoForge/view/cli/command-line.html#checking-a-profile).
- **Your data can live somewhere other than the per-user folder.** Create a `data` folder beside the NfoForge executable and that release becomes portable, keeping everything in it. Or pass `--data-dir PATH` to the desktop app or the command line to use a folder for that launch, which is what a container or a script wants. See [Where Your Settings Are Kept](https://jesterr0.github.io/NfoForge/view/getting-started/install.html#where-your-settings-are-kept).
- **Plugins can name their wizard page as a string**, `wizard_page="my_plugin.pages:InputPage"`, which is only imported when the desktop app builds its wizard. A plugin that does this loads in the command line, where there is no Qt, and its other capabilities (a token replacer, say) work there; one that passes the class still works in the desktop app but cannot load in the command line. See [Wizard pages](https://jesterr0.github.io/NfoForge/view/plugins/plugin-system.html#wizard-pages).
- **Run presets.** A `[presets.NAME]` table in a config profile names a set of upload options -- trackers, image host, screenshot count, rename, mode, tokens -- for `nfoforge upload --preset NAME`. Options given on the command line win over the preset.

### Breaking

- **The Python package is now `nfoforge` instead of `src`.** Plugins must import from `nfoforge.plugins.api` (and any other host module) instead of `src.plugins.api`. There is no compatibility alias: a plugin still importing `src.*` fails to load and is reported in **Settings -> Plugins**. The change is a find-and-replace of `src.` with `nfoforge.` in a plugin's imports.
- **`start_ui.py` is gone; the desktop app starts with `uv run nfoforge-gui`** (or `python -m nfoforge.frontend`). The launcher now lives inside the package, so a source checkout synced with `uv sync` has both commands: `nfoforge` for the command line and `nfoforge-gui` for the desktop app. The released builds are unchanged.
- **Qt is now an optional install, the `gui` extra.** The command line does not need it, so it no longer pulls it in. From a source checkout, install with `uv sync --extra gui` to use the desktop app (the `dev` and `build` extras include it). Started without it, `nfoforge-gui` says so and exits. A plugin that imports Qt as it loads -- usually one that adds a wizard page -- cannot load in the command line, and is reported as not loaded there.

### Changed

- Updated numerous dependencies.

## [1.2.3] - 2026-10-15

### Added

- **The data folder can live wherever you want it.** **Settings -> General** gained a change button beside the data folder. Pick an empty folder and NfoForge copies your profiles, templates, cookies, tools, logs and saved jobs into it, then restarts using it. Generated run output is not copied: every run regenerates it and Clean Up would delete it anyway. Your old folder is left untouched, so you can check the new one before removing it. Pick a folder that already holds NfoForge data -- a second drive you used before, or a backup -- and it is used as it is, with nothing copied. A folder holding anything else is refused, as is one inside NfoForge's installation, which an update replaces.
- **Settings follow the data to its new folder.** Profiles store the working directory and tool paths in full, so a straight copy would keep reading saved jobs and tools from the old folder until you deleted it, then fail. Every setting naming a path inside the old folder is rewritten to the same place in the new one. Comments, quoting and every other value in your files are left exactly as they were.
- **The plugins folder can be moved on its own.** **Settings -> Plugins** gained the same change button. A folder that already holds plugins is fine, so you can point it at a folder of checkouts. When the new folder is empty, NfoForge offers to copy your installed plugins across. Only plugin code moves: plugin settings and credentials stay in the data folder, because plugins find that location themselves. Importing a previous installation now copies its plugins into whichever plugins folder is in use.
- **A missing data folder is reported instead of being replaced.** If a folder you chose is not there at launch, for example because its drive is not connected, NfoForge says so before touching anything. You can **Retry** once the drive is back, switch to **Use Default Folders**, or **Quit**. Starting anyway would have created an empty folder in its place, which looks exactly like losing every profile.
- Your folder choices are recorded in `location.toml` in the default per-user folder (`%LOCALAPPDATA%\nfoforge` on Windows). That is the one file that stays behind, because it is what finds everything else. `NFOFORGE_DATA_DIR` still takes precedence when it applies, so a rehearsal never follows the real file out of its isolated tree.

## [1.2.2] - 2026-09-21

### Fixes

- Didn't pin latest version causing update notification to be displayed.

## [1.2.1] - 2026-09-20

### Fixes

- Verbiage for migration to appdata runtime.

## [1.2.0] - 2026-09-19

### Added

- **qBittorrent can be reached with an API key instead of a username and password.** qBittorrent 5.2.0 generates one under Options -> Web UI and sends it as a bearer token, so it is not tied to the account you sign in to the Web UI with, and it can be rotated or deleted there without touching your password. **Settings -> Clients -> qBittorrent** gained an **Authentication** choice: pick **API key** and the user and password fields grey out; pick **Username & password** and the key field does. qBittorrent takes one or the other. With a key in play it refuses the login endpoint outright, so only the mode you select is stored, and switching to a key clears the saved password. Existing setups keep working on username and password until you change the mode.
- **A key aimed at a qBittorrent too old to have keys is refused rather than accepted.** Those versions ignore the header the key travels in. If you have also turned authentication off for the address NfoForge connects from -- the usual arrangement for a client on the same machine -- they then answer as though the key had been accepted, and the connection is anonymous with nothing saying so. NfoForge reads the Web API version after connecting and reports what it found, so a key that is doing nothing cannot look like a key that works.
- **Encode logs can travel from plugins into an NFO.** A plugin can set `context.shared_data.encode_logs` before the final review; Pre-upload shows that content in an editable text box, and the new `{{ encode_logs }}` NFO token renders the reviewed value. Saved and prepared jobs retain it.
- **Plugins can be run from your checkouts instead of being copied in.** Plugins load from your data folder, so developing one meant copying it there after every edit, and the copy is a snapshot -- the first time you forget, you are testing the previous version. `NFOFORGE_DEV_PLUGINS` points NfoForge at a different plugins folder: a folder of checkouts, one directory per plugin, so several can be worked on at once. Name more than one folder by separating them the way `PATH` separates its own. It **replaces** your plugins folder rather than adding to it, which is the rule `NFOFORGE_DATA_DIR` already follows -- a development run is then the same arrangement a real installation has, load order and ID collisions included, rather than a fourth thing that exists nowhere else, and a plugin can never be quietly picked up from a copy you had forgotten was installed. Because the path was typed on purpose and has taken the real folder out of the run, a folder that is missing or holds no plugins is reported in **Settings -> Plugins** rather than passed over -- as is naming a plugin where a folder of plugins belongs, which NfoForge recognises and says so. That screen also names the folders in force, and still names the plugins folder, which **Install** still writes to. A restart is still required, and released builds ignore the variable -- a plugin is trusted Python running inside NfoForge, so the environment does not get to decide what a release imports. See [Working from a checkout](https://jesterr0.github.io/NfoForge/view/plugins/plugin-system.html).
- **A configuration can leave the machine.** **Settings -> General** gained an export button beside the data folder, writing the profiles you pick -- and the NFO templates they name -- to one `.zip`. Until now the only way to move a setup to a second machine, keep a backup of one, or hand a working tracker configuration to someone else was to copy a profile out of the data folder by hand, and a profile copied on its own arrives broken: it names its templates by filename, and those live somewhere else. See [Sharing and Moving a Configuration](https://jesterr0.github.io/NfoForge/view/getting-started/sharing-configs.html).
- **Credentials are removed from an export unless you ask for them.** Tracker API keys, RSS keys, passkeys, announce URLs, usernames, passwords, two-factor seeds, session cookies, torrent client logins and your TMDB key are blanked, and the summary lists every value that was removed. Your releaser name and group tag are not credentials and are kept -- they are usually the reason a setup is worth sharing. Ticking **Include credentials** keeps everything, for moving to another machine of your own.
- **Importing a bundle shows what it would do before it does any of it**, and never overwrites. A name already in use is resolved by one choice for the whole import: keep both (the incoming copy lands as `name (2)`), skip, or replace -- and replace keeps a dated copy of what was there in an `old_configs` folder beside it. A template that is already present and identical is recognised rather than copied again, so importing the same bundle twice does not fill the templates folder with duplicates.
- A profile imported alongside a template that had to be renamed is repointed at the template that arrived with it. Left alone it would name the template that was already here, and render a different NFO from the same settings with nothing on screen saying so.
- Settings that named a location on the exporting machine -- the working directory and the paths to FFmpeg, FFprobe, FrameForge and mkbrr -- are cleared on the way in and reported. They are almost never right on another machine, and a path pointing at a drive that is not there fails in the middle of a run rather than at import.
- A bundle written by an older NfoForge is migrated through each schema version as it is imported. One written by a newer NfoForge is refused with a sentence saying so, rather than landing and taking the next launch down. So is a profile that fails validation for any other reason: the whole import stops and nothing is written.
- The import button also accepts a bare `.toml`, because **Save As** produces exactly that and users already have them.
- **An import keeps a copy of its summary**, appended to `logs/migration.log` beside the upgrade's. The window is shown once and nothing on it is rechecked, which is exactly why the upgrade keeps a transcript; an import from Settings changes the data folder the same way and had been leaving no trace of what it renamed.
- The import summary **names plugins an imported profile selects but which are not installed here**. Those capabilities silently fall back to NfoForge's own otherwise -- visible under Settings → Plugins afterwards, but the summary is the moment you are looking. Availability is read from what is on disk rather than from what loaded, so a user with external plugins switched off is not told every selection is missing.
- **Plugins can be installed from Settings.** **Settings -> Plugins** now names the plugins folder, opens it, and offers **Install** from a folder or from a `.zip`. Copying a folder in by hand still works and is still documented; what this adds is the checking. A manifest that is missing or malformed, a module it names that is not there, or an ID a shipped example already uses was only ever discovered on the next launch, in the discovered-plugins table, with the folder already on disk and nothing offering to remove it. All of that is refused before anything is copied, by the loader's own manifest reader rather than a second copy of it. An archive or folder wrapping the plugin one level down -- the shape a downloaded repository unpacks into, and the commonest reason a hand-copied plugin is simply not seen -- is recognised rather than refused.
- **A plugin whose ID is already installed is an update rather than an error.** Refusing it -- which it did at first -- left deleting the folder by hand as the only route, which is the work the installer exists to remove. The dialog says what is being replaced and reads Update; the copy you had is moved into `old_plugins` inside the plugins folder, timestamped, where NfoForge cannot load it but you can still get at it. NfoForge cannot say which of the two is newer: a plugin's version lives in the code it is being asked for permission to run.
- An install is still refused when the module name is already claimed, not only the ID. The loader resolves a module by name and rejects a second one from a different location, and plugins built from the same shipped example start out sharing the example's module name -- so this is the likelier of the two clashes, and the one that reads most like an install that silently did nothing.
- Installing asks first, naming the plugin's ID, its module and where it came from, and repeating that a plugin is trusted code loaded into NfoForge itself. **Nothing is imported or executed while installing** -- the checks read the manifest only -- so a file dialog cannot run someone else's code before it has been accepted. A restart is offered afterwards, since plugins are imported once at startup.
- A plugin copied in this way is filtered the same way the upgrade filters one: virtual environments, `.git`, bytecode, build and coverage output are left behind, while source, tests, documentation and resources come across.
- Archives from anywhere else are treated as untrusted. An entry naming an absolute path, a drive, a parent directory or a symlink is refused outright rather than quietly sanitised, as are archives with implausible entry counts or uncompressed sizes -- and a member that turns out to be larger than its own header claims stops mid-read.
- **A one-time upgrade on first launch brings your existing settings across.** NfoForge looks in the folder it is running from for a previous installation and offers to import it, to let you point at a different folder, or to start fresh. Everything is copied and nothing in the old installation is deleted or modified, so declining or getting it wrong costs nothing. You are asked once per machine and never again.
- A summary afterwards lists every folder that was copied or moved, with sizes, and everything that still wants a decision: files of your own that were sitting in the data folder, run output you could reclaim, settings that point inside the old installation and will stop working when you delete it, and settings naming a tool that is not on disk at all -- usually because the folder holding it was renamed or moved at some point. The window is shown once, so a copy is kept in `logs/migration.log` inside your data folder -- safe from log tidying, and added to rather than replaced if you import again later.
- Two settings are corrected automatically as they arrive: a working directory that was NfoForge's own data folder becomes the `workspace` folder inside it, and a dependency stored in the old `apps` folder is repointed at its new home in `tools`. Both are reported rather than applied silently.
- If the profile that was in use does not arrive with the rest, NfoForge says so. Without that it would generate a fresh profile under the same name and start on defaults -- plugins off, trackers unconfigured -- with nothing explaining why the settings looked wrong.
- **Settings -> General** gained an import button beside the data folder, so declining the upgrade at first launch is not a decision you are stuck with. It runs the same import at any time.
- Nothing is ever overwritten or merged during an import. Anything that would land on an existing file or folder is put in `migration-conflicts` inside your data folder instead, keeping the shape it would have had, and what was already there is left untouched.

### Changed

- Python version 3.13.15 is now the pinned version, there was some path fixes that was backported to this version.
- **Your settings and data now live in a folder of your own, outside the application.** Profiles, program preferences, plugin settings, tracker cookies, NFO templates, plugins, bundled tools, logs and saved jobs move to `%LOCALAPPDATA%\nfoforge` on Windows, `~/Library/Application Support/nfoforge` on macOS and `~/.local/share/nfoforge` on Linux. Every earlier version kept all of it inside the application folder, under `bundle/runtime`, which meant extracting a new release over an old one put your own files in the path of the ones being replaced. Upgrading is now a matter of replacing the release folder and nothing else. Running from source uses a separate folder, `nfoforge-dev`, so a source checkout and an installed release no longer share profiles, credentials or saved jobs. See [Upgrading](https://jesterr0.github.io/NfoForge/view/getting-started/upgrading.html).
- Saved jobs and run output move into a `workspace` folder inside the data folder, keeping deliberately saved work and disposable output apart at the top level rather than side by side.
- Updated platformdirs and pyside6.

### Fixed

- **Test** on the qBittorrent client now says why a login was refused. It reported a bare "Failed" and threw the reason away, so a wrong password, an unreachable host and a rejected key all looked the same.
- **macOS builds can find the files shipped with them again.** NfoForge looked for its own bundled configuration, fonts, images and documentation in a folder beside the executable -- a path that does not exist inside a `.app`, where macOS keeps them in `Contents/Resources` and links them from `Contents/Frameworks`. Everything in the release was therefore unreachable, including the default configuration that is read while settings are loading. The location now comes from PyInstaller itself rather than being derived from the executable, which is correct on all three platforms; Windows and Linux resolve to the same folder they always did.
- **Clean Up** in **Settings -> General** now empties only the `processing` folder rather than everything in the working directory except saved jobs. Anything else you kept in a working directory of your own -- and, when the working directory was left at its default, everything NfoForge itself stored there -- was previously fair game.
- A saved job's screenshots are found again after the job folder has moved. The paths recorded inside a job are now resolved against the folder the job is actually in, so a job survives the upgrade rather than reading as though its images had been lost.
- The FrameForge index cache moves into the workspace with everything else, where the code that reads it looks. Left beside it, the cache would have been kept but never read again, which costs a re-index for no benefit.
- Run folders written directly into the working directory by older versions are collected into `processing`, where Clean Up can reach them. They were reclaimable before the upgrade and would have been stranded after it.
- The example plugins shipped with NfoForge are no longer imported from a previous installation, where they would collide by ID with the ones in the release and fail to load.

## [1.1.17] - 2026-09-16

### Added

- **The Series Match page picks the TVDB ordering that fits your files** instead of whichever one TVDB happened to serve first. Every ordering is scored on how many of the episodes your filenames claim it actually lists, and on whether each filename's own episode title matches the episode its number lands on; the best fit is pre-selected and each entry in the **TVDB Order** list shows what it was scored on -- `Aired Order — 20 eps · 20/20 matched · titles 100%`. This is the fix for a whole pack coming out misnamed: every ordering of a season has an episode 3, so a release numbered against one binds cleanly to another and renames itself wrong at full confidence with nothing on screen saying so. Picking a different ordering by hand still works, and now re-reads your existing rows against it rather than clearing them.
- **Title matching understands multi-part episodes.** It could only ever answer with a single episode, so a file named after a two-part story -- one carrying no episode numbers at all -- matched half of it and left the other half with no file to give it. Consecutive provider episodes whose titles agree once their part markers are stripped are now treated as one story, and a file named for the story maps to all of it, exactly as a parsed `S01E01-E02` does. A file naming a part still maps to that part: `A.Moral.Star.2` resolves against the story's own episodes rather than by pattern, so a bare trailing number counts as a part where it fits the group, and a title that merely ends in a number -- `Apollo 13` -- is left alone.
- **Numbers and titles are weighed together rather than tried in turn.** Where a filename states a season and episode the selected ordering does not list, its episode title is consulted before the numbers are accepted unverified: a strong match to an episode no other file holds wins and the row reads `title`, while a weak one leaves the parsed numbers standing. The bar is deliberately higher than the general fuzzy threshold, because this overrides a number the filename states plainly. An episode another file already covers is never offered to any matching stage.
- **A new Matched Episode column** naming the episode each row actually resolved to, so a number that looks right while pointing at the wrong episode is visible before anything is renamed.
- **The Episode(s) column takes a span**: `1-2` for a file covering both parts of a two-part episode, `1,5` for two episodes that are not adjacent. A span could previously only come from the filename, and retyping the episode silently dropped it -- there was no way to say a file covered two episodes, or to narrow one that did not.
- **A Title Override column**, replacing the episode title for one file. The existing override on the rename page applies to every file in the pack, so it could not name a single episode; a value typed here wins over it.
- **A DVD release format**, with its own filename and title tokens in Settings → Series. `EpisodeFormat.DVD` existed but was not among the supported formats, so choosing DVD order left naming on the Standard token set with no indication. It ships as a copy of the Standard pair, so nothing is named differently until you edit it, and a profile saved before these fields existed reads the Standard tokens for them. No schema bump.
- Image can now be retried again from the UI upon failure.
- Added support for backup image hosts on failures (be sure you have them enabled in settings first).

### Changed

- **A file covering several episodes is named after the title its episodes share.** `S01E01-E02` holding "Lost & Found (1)" and "Lost & Found (2)" now renames to `Show.S01E01-02.Lost.and.Found...` rather than dropping the title entirely -- it was the only name the file had, while every other file in the pack kept theirs. Part markers (`(1)`, `, Part 2`, `Pt. 2`) are stripped before comparing, and where the episodes have genuinely different titles none is used, since one episode's title would not describe the file. **Tracker release names are unchanged**: those trackers' own rules name the episode only where there is one episode to name, so a span still goes up unnamed there. A title typed in the new Title Override column applies in both.
- **Changing the episode ordering no longer clears every assignment.** The numbers on a row are your answer; only which episode each one names changes with the ordering, so rows are re-read in place and auto-matching fills in whatever is still unmapped.
- Updated platformdirs.

### Fixed

- `&` is read as "and" when comparing titles instead of being dropped, so a provider's `Lost & Found` and a release's `Lost.and.Found` are recognised as the same title rather than as a near miss. Matching also stops reading a release group tag as part of an episode title, which was enough to hide a part number sitting beside it.
- **A season and episode read cleanly from a filename is no longer discarded** when the selected TVDB ordering has no such episode. The row was left blank and the file handed to fuzzy title matching, which in a full pack binds it to an episode another file already holds -- so the pack failed with "Please ensure all files are properly mapped to episodes before continuing" while every cell on screen was filled in. The parsed numbers are kept, marked `parsed (no TVDB match)` and highlighted. Matching can no longer put two files on one episode by any route.
- **A hand-typed correction survives returning to the Series Match page.** Re-entering the page rebuilt the file table with empty cells while its change handler was live, which deleted every row's mapping on the way past, and auto-matching then recomputed the answer that had just been corrected. A mapping already committed -- including one restored with a saved job -- is also adopted on load instead of being rebuilt from scratch.
- **A file covering several episodes marks all of them as mapped.** Only its first episode counted, so a pack with a two-part premiere read "19/20 assigned" with the second part shown unassigned: a gap with no file to fill it and no way to act on it, while validation was in fact already satisfied.
- **A refused mapping names the files.** One sentence covered three different situations and identified nothing; the message now lists the files with no episode number, or the episode two files are fighting over and which files they are, and the first offending row is selected.
- Episode titles are read from the filename rather than from the directories above it. GuessIt was handed the whole path, so for a pack inside a folder carrying its own release info the grandparent was read as the show name and every file's episode title came back as the containing directory's name -- the same wrong value for the whole pack. Season and episode were unaffected, so the damage only showed through fuzzy matching. A season carried only by a `Season NN` parent folder is still found.
- A row whose recorded `episode_end` sits below its episode number claimed no episode at all yet still passed validation. A non-contiguous file recorded as episodes 1 and 5 was read as covering all five by two of the three places that expand a row, which over-claimed three episodes no file held.
- Validation compares the input files one by one rather than by count, so a leftover row for a file no longer in the list cannot make the totals agree while a genuinely unmapped file goes unreported.

## [1.1.16] - 2026-09-14

### Added

- **The title on the search page can now be any of the alternative titles TMDB publishes for a record**, not only the one TMDB itself goes by. A picker under the selected title opens on TMDB's own title and lists the alternatives beneath it -- so `Star Trek` can go up as `Star Trek: The Animated Series` without editing anything by hand afterwards. Each row holds the title and nothing else; the region it is listed for and TMDB's note on it sit under the picker, where they cannot be mistaken for part of the name. The choice is what `{title}`, `{title_clean}` and `{title_exact}` render as, which covers the tracker release name, the renamed file and the NFO; `{original_title}` still carries TMDB's original-language title. Nothing changes for a release where the default title is already right, and the list is only fetched when the picker is opened, so searching costs no extra requests. A metadata transformer plugin no longer overrides a title picked this way.

### Fixed

- **A film whose title carries a period keeps it** in the release name on the eight trackers that build their own: Aither, LST, ReelFliX, BeyondHD, DarkPeers, ShareIsland, UploadCX and OnlyEncodes. `Tucker and Dale vs. Evil` was going up as `Tucker and Dale vs Evil`, and `Monsters, Inc.`, `E.T. the Extra-Terrestrial` and `S.W.A.T.` lost theirs the same way. Those eight name a release from TMDB's title exactly, and the step that turns a dot-separated release name into a spaced one was being run over a title that had never been dot-separated -- so it replaced the film's own periods along with separators that were not there to find. Audio channel layouts and `H.264`/`H.265` are unaffected, as they already were. Filenames are unchanged, and so is SeedPool, which names uploads after the release itself and still writes `Tucker.and.Dale.vs.Evil.2010...`. On the trackers that render your own global title template the title still comes out however that template and your title cleaning rules say: `{title_clean}` flattens punctuation by design, where `{title_exact}` does not.

## [1.1.15] - 2026-09-12

### Changed

- The packaged **movie** filename and title templates now write the resolution before the source -- `Movie Name 2026 2160p UHD BluRay ...` -- which is what the five series templates have always done. Nothing distinguishes a film from a season here, so the two orders were an inconsistency rather than a choice, and resolution-first is the order Aither, LST and ReelFliX require in a title. This only changes the starting point for a new configuration: your own renaming tokens are untouched, and BeyondHD titles are unaffected either way, since BeyondHD's own rules set that order.

### Fixed

- **BeyondHD** release titles put the source back in front of the resolution on a disc -- `Movie Name 2026 UHD BluRay 2160p ...`, not `... 2160p UHD BluRay ...`. BeyondHD is the only tracker here that leads with the source, and the rule was only being applied when you had picked a quality on the rename page by hand. Every run that did not -- renaming switched off, or a source NfoForge detected for you -- was named the web way. WEB-DL titles are unchanged and still lead with the resolution. The same fix restores BeyondHD's DVD order and the LST and ReelFliX DVD rules, which read the same answer.
- **qBittorrent 5.2 and newer** reported "qBittorrent injection failed" for torrents it had in fact added, and skipped super seeding on the way out. qBittorrent changed what its Web API answers an add with in 5.2.0 and NfoForge was still reading the old answer; testing the client kept passing, because that only signs in. Injecting a torrent the client already has now reports that plainly instead of raising an error. Older clients are unaffected.
- **LST** uploads no longer carry `Theatrical Cut` in the release name. LST forbids both `Theatrical` and `Theatrical Cut` there, and a theatrical release had been going up as `Movie Name 2026 Theatrical Cut 2160p ...` ever since the cut became part of the title. Aither, ReelFliX and BeyondHD allow it and are unchanged, so the same release is still named with its cut on those.
- Release titles on **Aither**, **LST**, **ReelFliX** and **Blutopia** now use the cut spellings those trackers publish: `Director's Cut` rather than `Directors Cut`, and `Extended` rather than `Extended Cut`. Filenames are unchanged -- they keep the apostrophe-free spelling -- and so is BeyondHD, whose cut rules have not been gathered.
- **Special Edition** is now treated as a cut rather than as packaging, so it reaches the title and the filename instead of being dropped. ReelFliX and Blutopia both name it among their cut examples. `Collectors Edition`, `Limited Edition`, `Criterion Edition` and the rest are unchanged and still belong in the description.
- An edition ending in **Cut** that NfoForge does not recognise -- `Assembly Cut`, `Rogue Cut` -- is now kept in the title and the filename instead of being silently dropped. Only the cuts with a published spelling were recognised before, so accepting one of these on the rename page had no visible effect anywhere. A recognised cut still wins, so `director's cut` continues to come out as `Directors Cut`, and an edition that does not name itself a cut is still left to `{edition}`.

## [1.1.14] - 2026-09-10

### Fixed

- **Save Job** on the process page failed with "'bool' object is not iterable", every press, just after you had named the job. The button passed its own pressed state to the save as the set of trackers to keep, and the save died as soon as it read that set. Nothing was written and nothing was left behind. **Prepare && Save Job** and the offer to save the trackers a run could not upload were never affected.
- Applying settings with qBittorrent's save location mode set to **Template** and the template left empty failed with a configuration error naming an internal config key. The check ran during the save at the end of an apply, so the window stayed open with your other changes applied in memory and nothing written to disk, and later saves in the same session kept failing until the field was filled in or NfoForge was restarted. Apply now says which field needs a value and takes you to **Clients**, leaving the rest of your changes alone.
- Settings that cannot be written to disk -- a read-only location, a full disk, a path the system refuses -- now tell you so instead of failing with a configuration error. Apply leaves the settings window open so your values are still there to retry, and **Save As** stops at the failure rather than carrying on to apply settings it could not write.

## [1.1.13] - 2026-09-07

### Added

- Independent pack-level and per-episode release claims.
- Per-episode editing for edition, resolution, localization, re-release, remux, hybrid, and streaming service claims.
- Bulk actions to apply pack claims to all episodes or restore detected filename values.
- Season pack folder/torrent name preview.
- Filename-claim logic with explicit override/clear behavior.

### Changed

- Pack metadata no longer automatically cascades into episode filenames.
- Updated dependency platformdirs

### Fixed

- Fixed movie claim detection being incorrectly overridden by files in folders such as Extras.

## [1.1.12] - 2026-08-31

### Changed

- The two **Colon Replacement** dropdowns on the movie settings page now say which they govern, Filename and Title, matching the series page. Both carried the same label, and the filename one sits apart from the box it belongs to.
- Improved apply time for new config validation to prevent warnings for un-committed settings.

### Fixed

- A subbed or dubbed release detected by a plugin pre-fills Localization on the **series** rename page, not just the movie one. Plugins write the same answer for a film and a season, but the series page never read it, so on a season the value was discarded and the release went out unmarked.

## [1.1.11] - 2026-08-29

### Added

- **Your release group is a setting now**, in Settings -> General beside Releasers Name. It pre-fills the rename page's Release Group and is what `{release_group}` prints wherever the rename page has not run. The value was always in the config file but had no field to set it in.
- A seventh claim switch, **Release group**, alongside the other six on the movie and series settings pages. Off means the group in an input filename is never read -- not into the field, and not into your output.

### Changed

- Configuration schema 13. The movie and series release group settings fold into one entry in `[general]`. Your release group is who you publish as rather than a property of a film or a show, so it is one value for both. A profile with either of the old keys set keeps it; the movie side wins if somehow both were.
- **The release group in your output is only ever one you chose.** It comes from the rename page's field, or from your configured group where that page has not run. Nothing reads a group out of the input filename except the claim detector, which the new switch governs. Previously the renderer parsed the filename itself, so it could print the group of whoever made the file you were working from, regardless of what the rename page showed.
  - Clearing the Release Group field on the rename page now publishes with no group, rather than falling back to your configured one. It is the whole answer for that release.
  - A profile with renaming disabled and no release group configured emits no group. Set yours in Settings -> General.
- Now shows human readable pice sizes when generating torrents on the process page.
- Updated dependencies:
  - platform dirs
- MediaSearch changes:
  - MediaSearch page only warns if titles have identical name AND year.
  - MediaSearch no longer shows numbers.
  - Rebuilt media search page to look a lot better/make better use of the space
  - Initially selects the closest title and release-year match instead of the first search result.

### Fixed

- The NFO template preview shows the release group the NFO will actually carry. It rendered your edition from what you chose on the rename page but parsed the group out of the filename separately, so typing a group and previewing the template showed two different groups.
- The filename and title examples on the movie and series settings pages show your configured release group instead of the example filename's `SomeGroup`.
- With renaming disabled, editions, frame sizes, re-release markers and the rest are read from the input filenames again. Claim detection only ever ran on the rename page, so a run that skipped it rendered every claim empty.

## [1.1.10] - 2026-08-26

### Added

- Now automatically checks github for updates on app launch ~4 seconds after launch (once every 12 hours / can opt-out in Settings -> General)

### Changed

- Configuration schema 12. **Enable mkbrr** moved from Settings -> General to Settings -> Dependencies, next to the mkbrr path it governs -- no more jumping between tabs to turn it on and point it at a binary.
- **BeyondHD release titles order their components differently.** Three changes, to BeyondHD alone:
  - A Blu-ray, UHD Blu-ray or DVD source leads its resolution -- "BluRay 1080p" rather than "1080p BluRay". A WEB-DL is unaffected.
  - Frame size, cut and localization are stated in that order immediately ahead of the source: "IMAX Directors Cut Subbed REPACK UHD BluRay 2160p". The frame size and the cut previously came the other way round.
  - A subbed or dubbed release is marked as one. BeyondHD had no localization component at all, so the claim was detected and shown on the rename page but never reached the title. It is the only tracker that states Subbed: Aither, LST and ReelFliX suppress it.

### Fixed

- A season pack is named after its season on every tracker with hardcoded title rules -- "Show S01 BluRay ..." rather than "Show S01E01-05 BluRay ...". A pack maps every episode it contains, and the title was reading those mappings as an episode range, so it disagreed with the filename beside it and with the season/episode values sent to the tracker. Only a release covering every episode TVDB lists for the season is named this way: a partial pack keeps its episode range rather than claiming a season it does not contain, as does a release whose season TVDB cannot list.
- Plugin uses the correct case sensitive name in the status bar vs the internal name.

## [1.1.9] - 2026-08-26

### Added

- **Chevereto v3 and v4 hold as many sites as you like**, each labeled however you want, instead of one site each. Use **Add Chevereto Site** above the list in **Settings -> Screenshots -> Image Hosts Configuration** to add one, and the **Remove Site** button on a site's own row to delete it. Any site running Chevereto works -- [ptscreens.com](https://ptscreens.com/) is offered as a preset that fills in its URL for you. Renaming a site keeps every per-tracker selection and saved job pointed at it.
- Six per-category switches for what NfoForge reads out of an input filename -- edition, frame size, localization, re-release, remux and hybrid -- under a master toggle, on both the movie and series settings pages. These replace a single flag that no longer reached anything, so a claim you did not want could not be turned off and one you did want could not be turned on.
- Season and episode mapping rows record which TVDB ordering they came from. The same season/episode pair names a different episode in each ordering, so a lookup now answers from the ordering the row was matched against.
- Can now search via TMDBID/TMDB URL.
  - Improved code related to search.
  - Added a new help button to the right of the search label for information regarding these changes
- New NFO template tokens: `{{ plot }}` for the overview/plot text, and `{{ imdb_url }}` / `{{ tmdb_url }}` for the full IMDb/TMDB links (TMDB uses the correct `/movie/` or `/tv/` path automatically). `{{ plot }}` follows your selected TMDB language, the same as `{{ title }}` already does.

### Changed

- Configuration schema 11. A profile that had a Chevereto v3 or v4 site configured keeps it as a labeled site named "Chevereto v3"/"Chevereto v4", and the trackers pointed at it stay pointed at it. A slot never configured migrates to no site at all rather than an empty one.
- **Tracker release titles are built from each tracker's own published naming rules.** Those rules are enforced rather than offered as an editable per-tracker template, so the **Format Title Tracker Overrides** controls are gone from the movie and series settings pages. The global **Format Title Tokens** template stays yours: it is what trackers with no published rules of their own still render.
  - BeyondHD changes most -- dynamic range, audio spelling and order, DVD component order, and a bug that mangled channel layouts.
  - ReelFliX puts video ahead of audio on a remux, which its rules require. Its shipped template was a near copy of BeyondHD's, so every remux had been emitting audio first.
  - Aither, LST and ReelFliX gain a Dub component, marking a dual-audio or dubbed release.
  - Dark Peers, ShareIsland, UploadCX and OnlyEncodes: series titles follow the tracker's own layout rather than your global template, punctuation in a title is preserved rather than flattened, and an episode title is included where the release covers a single episode.
  - The **Overview** dialog shows each tracker's title for review rather than for editing. Cancel if one looks wrong; NFOs are still editable.
- A prepared job builds its title from current rules when it uploads, rather than reusing the one frozen when it was prepared, so a rules correction reaches a job prepared before it. Its NFO is still reused as saved, so a queued job still runs unattended.
- Configuration schema 10. Loading an older profile discards its per-tracker title overrides; the global movie and series title tokens and colon settings are preserved.
- A file covering several episodes no longer describes itself by the first of them. `{episode_title}`, `{episode_air_date}` and `{episode_number_absolute}` are omitted for a span rather than naming one episode as though it described all of them.
- All six multi-episode styles render distinctly. Some previously produced identical output.
- `{episode_title_exact}` applies no formatting, matching `{title_exact}`. It used to strip characters, which meant the two halves of one tracker's title disagreed about the same string.
- Now restarts NfoForge when the plugin system is toggled on/off.
- Updated dependencies:
  - platformdirs

### Fixed

- `H.264` and `H.265` keep their period in tracker titles. On every tracker that strips dots from a release name they were reaching the tracker as `H 264` and `H 265`.
- An empty release title is never silently uploaded as the filename. A tracker with hardcoded rules refuses the upload and names itself; a tracker rendering your own template falls back to the release name and logs that it did.
- `{cut}` sees an edition supplied on the rename page, not only one supplied by the upload path.
- Dubbed releases are detected and marked.
- The over-1080 dynamic range token no longer drops HDR at 1080p.
- An episode's own claims still reach its filename in a pack where the episodes disagree.
- Folder names render without a round-trip through a filename extension.
- Checked trackers could be un-checked during tv flow if they didn't support it and would stay un-checked for the next movie run
- Small logging related error

## [1.1.9] - 2026-08-19

### Added

- Completed uploads are now retained as reusable job archives. Use **Jobs → Add Trackers** to publish the same prepared release to additional trackers later, even when the original media is no longer available to NfoForge. The archive carries the neutral torrent, MediaInfo, screenshots and release metadata; adding trackers walks the usual **Trackers → Pre-upload → Process** pages, so their NFO templates, release notes and client options are all settled before the run starts.
- Saved archives track confirmed and uncertain uploads separately, prevent selecting a confirmed tracker twice, and let uncertain results be resolved before retrying.
- Ability to select media search type (movies vs. tv or both) in General -> Settings
  - This controls the flow for the rest of the program and disables one or the other if not set to both
- MediaSearch now gathers TVMaze metadata
- Season packs can now be opened in any layout, including seasons kept in separate `Season NN` subfolders. The opened folder is renamed from the **Season Folder** token (rendering `{season_number}` as a range, e.g. `S01-S05`, for a multi-season pack) and each season subfolder is renamed for its own season. Previously a pack whose episodes were not all sitting directly in the opened folder had its filenames renamed but every folder left with the source's name.
- New **Season Subfolder** token in Settings -> Series, for naming each season subfolder in a nested pack. Leave it blank (the default) to reuse the Season Folder token, which is what a flat single-season pack has always done.
- Subtitles and per-episode `.nfo` files named after an episode now follow it through a rename, keeping any language or ordering segment (`ep01.en.srt` -> `Show.S01E01....en.srt`). Anything else in the pack, such as an `Extras` folder, is left untouched and moves with the folder around it.
- A pack spanning several seasons now asks for confirmation before uploading to UNIT3D trackers, which record a single season per upload and will file it under the lowest one.

### Changed

- `{total_seasons}` and `{total_episodes}` are described as series-wide totals from TMDB/TVDB, which is what they have always returned -- they do not count what the release contains.
- Improved **Media Search** UI
  - Now shows poster
  - Combines plot/info section
- Now passes all media identifiers to TorrentLeech other than animeid (we'll let TL auto detect this one as we send it up as anime via the category)
- Updated dependencies:
  - Qbittorrent-API
- Media search window now warns when there are multiple titles with the same name/year to make sure the user takes the time to select the correct one.

### Fixed

- Audio codec edits made in the rename wizard now reach tracker title templates that split Atmos into its own token. LST and Aither no longer ignore the edit, and LST's default E-AC-3 Atmos title remains ordered as `DD+ 5.1 Atmos` rather than `DD+ Atmos 5.1`. Tracker-override previews now also follow the Enable Override checkbox instead of always showing the stored override.
- Opening a folder no longer treats subtitles, `.nfo` files, artwork and sample clips as episodes. They were sent to MediaInfo, listed on the **Series Match** page as files needing an episode number, and rendered into `{episode_mediainfo}`/`{episode_metadata}`. Only video files are collected now.
- Saving a job no longer discards the state a plugin left on it. Anything a plugin stored as a file path, a MediaInfo object, a MediaInfo track, an enum, a tuple, a set, or a mapping keyed by one of those was dropped at save time without failing the save, so the loss only surfaced on resume, as the plugin failing to read data it had put there itself. These now round-trip, and a value NfoForge genuinely cannot store still costs only itself rather than the mapping around it. A restored track is the restored MediaInfo's own track, so an audio map keeps pointing at the file it describes.
- A saved job now stores MediaInfo for every file it can reach, not just the ones in its own file list. A plugin holding a per-episode source had no dump saved for it and nothing to restore it from.
- `{media_info_short}` renders from a saved job with the media absent, as `{media_info}` already did. It was the one token still reading the media file.
- Uploaded screenshots are recorded against the host that issued the URLs, so a tracker added to an archive later reuses them instead of uploading the same images again -- and an archive with no screenshots left on disk can still publish to any host it already used. Pointing such a run at a different host now fails with a message naming the hosts it can serve, rather than uploading with no images at all.
- A batch of screenshots that uploaded successfully is no longer thrown away when a different host in the same run drops an image.
- Running a job from the queue writes back what the run produced. The queue re-saved the job as it had been read from disk, so newly uploaded image URLs were lost and the next run paid for them again.
- A tracker whose upload could not be confirmed keeps its prepared title, NFO and image host in the archive while staying out of the run. Answering **Resolve uncertain → No, safe to upload** now makes it runnable again with the release you reviewed; previously only its name survived, so the answer had no effect.
- Adding trackers to an archive no longer discards a tracker left unfinished by an earlier run. Its prepared title and NFO are kept, it stays listed as pending, and it is selectable again -- before, it was listed but the run built no row for it.
- Updating a saved archive copies newly added screenshots into the job, so an updated archive no longer points into `processing/`, which **Clean Up** empties.
- A screenshot that has gone missing at save time keeps its place in the list instead of renumbering the ones after it, which had paired each remaining image with the next one's URL.
- Release size is recorded on every save, so the two trackers that size a disc release (BeyondHD, PassThePopcorn) no longer read the input path off the filesystem during a run that has no media.
- A post-upload plugin that fails no longer rewrites the tracker's result. Anything it raised other than a plugin execution error was caught by the generic upload handler, which recorded a provably failed upload as one that could not be accounted for and held back its prepared work.
- Adding trackers to an archive no longer dies partway through with `Failed to process trackers: You must supply 'name' or 'idx' arg when reading templates`. Resuming a job that still has NFOs to generate now starts on the **Trackers** page and continues through **Pre-upload**, which is where a tracker's NFO template is assigned; previously it jumped straight to processing, so a tracker that had never been given a template killed the run before it could generate anything or show the overview. A job that is already prepared still resumes directly at processing.
- Trackers a job has already uploaded to (or whose result is unresolved) are shown greyed out with the reason rather than hidden, and a resumed job's tracker selection no longer writes back into the profile's enabled flags.
- The "original media is not available" notice is logged once per run instead of on every press of **Process**, and no longer runs into the line above it. The Process page also carries it as a banner for the whole run.
- The `Trackers:` heading in the process log is closed properly, so the lines under it are no longer rendered as part of the heading.
- Preparing an ordinary saved job again prompts for a name as before, rather than silently overwriting the job that was opened.
- Fixed a freeze that could occur a short while after image generation. Qt reports its own warnings on whichever thread raised them, including its internal network thread, and the handler was building an error dialog there — parenting a window across threads and then running a modal loop off the GUI thread, which wedged the client.
- Qt warnings are now recorded in the log instead of interrupting with a dialog, and every Qt log line names the thread it came from. Genuine faults still raise a dialog, and only one at a time, so a burst of errors can no longer bury the window.
- Suppressed a harmless `QSslSocket` warning from the Media Search poster download.
- If the image viewer fails to open after generating images, the error is now reported and the client stays usable rather than remaining disabled.
- Media Search SVGs now theme properly/automatically for dark/light modes
- A bug when user selects **Start Over** in dark mode all the SVGs/icons could default to light mode even thought he client stayed in dark mode
- Template system:
  - Backend hardening: read_template now bounds-checks idx and catches OSError around the file open instead of letting it propagate; a stale entry is dropped from the cache and None is returned (every existing caller already treats None as "nothing to load," so this is a pure behavior improvement, not a contract change). delete_template uses unlink(missing_ok=True). load_templates tolerates a missing directory. save_template/create_template recreate the templates directory if it's gone.
  - Cross-instance sync: added a templates_changed global signal, emitted whenever a TemplateSelector creates or deletes a template. Every open TemplateSelector listens and resyncs: if its current selection still exists it just refreshes the item list (preserving the active selection and any unsaved edits in the editor); if its selection was the one deleted elsewhere, it discards it and falls back cleanly (with a status-tip note if there was unsaved text). This is what actually prevents the reported crash rather than just catching it after the fact.
  - Defense in depth: save_template()/delete_template() in the widget now look up the backend cache with .get() instead of [], so a stale selection warns/reloads instead of raising KeyError.
- Tracker uploads, searches, torrent downloads, and metadata lookups (TVDB, TVmaze, AniList) no longer negotiate HTTP/3. Some tracker servers' HTTP/3 support is flaky, which could surface as an upload, search, or download failing for no clear reason; HTTP/2 (falling back to HTTP/1.1 where needed) is used instead, which every one of these servers already supports reliably.

### Removed

- Bundled un-used SVG files

## [1.1.7] - 2026-08-14

### Changed

- Updated dependency platformdirs

### Fixed

- LST torrents now use the tracker-required `LST.GG` source flag instead of `LST`.
- JSON tracker API uploads now explicitly request `application/json`, preventing validation failures from being returned as HTML redirects that obscure the API error.
- Updated HUNO uploads for its new auto-mode API: descriptions and MediaInfo are uploaded as `.txt` files, season packs omit the episode field, and the registered torrent is resolved from HUNO's nested response before download. HUNO title overrides are no longer offered because auto mode generates the name from the torrent filename, MediaInfo and TMDB rather than accepting one; its Stream Optimized toggle is also removed because HUNO now detects that value from the audio format.
- LST's staff freeleech option now accepts and uploads the API's required 0–100 percentage instead of sending a boolean as 0 or 1. Existing enabled settings migrate to 100% automatically.

### Removed

- NFO template validation, this is up to the users to ensure they have a proper template per tracker

## [1.1.6] - 2026-08-13

### Changed

- Improved plugin collection for frozen builds (i.e. exe)
- Strip local state from local builds (not a issue with CI builder)

## [1.1.5] - 2026-08-13

### Added

- `{streaming_service}` token and a Service combo on the rename pages, for the streaming-service abbreviation (`NF`, `AMZN`, etc.) that Aither and LST require on web releases.
- `only_if`, `unless` and `default` token filters, documented under Token Replacer -> Flat Strings.

### Changed

- Per-tracker title overrides are no longer locked. Aither, LST, ReelFliX, HUNO, DarkPeers, ShareIsland, UploadCX and OnlyEncodes previously showed a read-only enforced title; every tracker's title is now the user's to edit, since what a tracker's site actually requires is still applied automatically at upload regardless. Existing profiles have the previously-locked value refreshed to the corrected packaged default on first load.
- PassThePopcorn no longer offers a title-override row -- its upload has no release-name field for one to fill.
- Aither, LST, ReelFliX and BeyondHD's packaged titles now match each tracker's published naming rules (correct component order for a remux/full disc vs. an encode/web release, REPACK/HYBRID, HDR omitted for SDR, BeyondHD's `-NOGROUP` for an untagged release). BeyondHD ships a packaged title for the first time.

### Fixed

- Some minor bugs (UI only) for users edit from overview
- Tracker titles could silently drop REPACK, REMUX and HYBRID.
- A remux's video codec could render as an encode's (`x264`/`x265` instead of `AVC`/`HEVC`).
- `{source}` rendered `WEBDL` instead of `WEB-DL`.
- The same token used twice with different filters in one template collapsed to a single value instead of resolving independently.

## [1.1.4] - 2026-08-11

### Changed

- Series title overrides are now editable for trackers that don't actually enforce a series title format (TorrentLeech, HUNO, ReelFliX, DarkPeers, ShareIsland, UploadCX, OnlyEncodes). These were greyed out on the Series Config screen while nothing was being enforced behind the lock. Aither and LST stay locked, since they do enforce one. Titles are unchanged unless you choose to set an override.
- TorrentLeech's title override is no longer locked on either screen. TorrentLeech dictates no title format -- the space-separated naming it wants is applied automatically to every upload -- so the override is yours to use like any other tracker's. Existing configs have the old setting cleared on first load.
- Token filters now apply to user tokens and to values overridden on the rename page, which previously ignored them -- `{usr_something|upper}` starts being honoured. An optional `:opt=` string is a literal and is no longer altered by the token's filters, so `{:opt=ep :episode_number|upper}` renders `ep 2` rather than `EP 2`.
- Updated dependencies:
  - platformdirs

### Fixed

- Fixed Aither and LST single-episode titles rendering as `S01E2` instead of `S01E02`. An optional prefix such as the `E` in `{:opt=E:episode_number|zfill(2)}` was attached before the token's own filters ran, so `zfill(2)` saw a value that was already two characters and padded nothing. Season packs and multi-episode files were unaffected.
- Fixed audio channel layouts such as `5.1` and `7.1.4` being mangled in tracker titles.
- Fixed HUNO titles ending in a stray `- )` when a release has no group tag.
- Fixed SeedPool uploads being named in prose rather than after the release. SeedPool wants the dot-separated release name (`Show.S01E02.1080p.WEB-DL.H.264-GRP`), but it was sharing the spaced formatting the other UNIT3D trackers use.
- Fixed TorrentLeech titles still mangling those layouts (`TrueHD Atmos 7.1` became `TrueHD Atmos 7 1`). Its packaged title rule replaced every period with a space before the layout-aware formatting could run.
- Fixed edited UNIT3D titles bypassing automatic title formatting.
- Fixed generated `.torrent` and `.nfo` files losing the end of the release name for season packs and any release opened as a folder. A folder named `Show.S01.1080p.BluRay.x264-Group` produced `Show.S01.1080p.BluRay.torrent`, dropping the codec and release group.
- Fixed the same truncation affecting trackers that read the release name off the input path, which could give a pack the wrong type, source or codec, and could shorten a duplicate-check search.

## [1.1.3] - 2026-08-10

### Changed

- Piece size is now chosen by one fixed curve based on release size alone, rather than by whichever tracker happened to be hashed first. One hash is shared by every tracker in a run, but mkbrr prescribes a different exact piece size per tracker, so the torrent was previously shaped by one tracker's rules and handed to all the others. The curve tops out at 16 MiB, which is at or below every supported tracker's limit, so it is valid for any combination of trackers -- including a prepared job resumed with trackers it was not built for. Two consequences:
  - Piece sizes change for some releases. Trackers that permit larger pieces than 16 MiB (TorrentLeech among them) now get more, smaller pieces on very large releases, and a correspondingly larger `.torrent` file. This is legal everywhere and is the safer direction to err.
  - The torf fallback now produces a torrent identical to mkbrr's. Both are given the same explicit piece size, so an mkbrr failure no longer silently changes the shape of the torrent.
- The per-tracker **Max Piece Size** setting is retired, since the curve is now the sole source. It is removed from new configs and dropped from existing ones the next time settings are saved; no action is needed.

### Fixed

- Torrents no longer inherit another tracker's identity. A run hashes the media once and clones that torrent for every other tracker, but the file it cloned from was the _first tracker's own torrent_ -- and for a UNIT3D tracker, uploading replaces that file in place with the copy the tracker's server hands back, before the next tracker is cloned. Every later tracker therefore cloned from a torrent a tracker's server had already edited. On a real LST, ReelFliX, TorrentLeech job this produced a ReelFliX torrent whose `created by` read `Edited by LST.GG. Edited by ReelFliX`, and a TorrentLeech torrent reading `Edited by LST.GG` with no edit of its own -- TorrentLeech is not UNIT3D, so it never redownloads and the wrong value reached its users. The run now hashes into a neutral base torrent that carries no announce, source or comment, is never uploaded, and lives outside every tracker's folder. Every tracker, the first included, gets a stamped clone of it, so no tracker's artifact is ever another tracker's clone source.
- A saved job no longer carries a stamped torrent forward. Jobs stored whichever tracker folder sorted first, so a resumed job could seed an entire run from one tracker's server-rewritten torrent. Jobs now store the neutral base, and a base saved by an earlier release is stripped of its announce, source, comment and `created by` when it loads, rather than being used as-is or thrown away.
- A tracker whose configured announce URL is not a URL now fails with a message naming the tracker and the setting. Previously the run stopped on a raw validation error that identified neither, and quoted the offending value back in full -- unreadable when what had been saved into the field was something like an NFO template.

### Removed

- MoreThanTV support is removed. The tracker no longer appears in the tracker list, the settings pages, the duplicate checker or the upload flow, and its uploader, search client and title formatting are gone from the codebase. No config migration is needed: an existing profile keeps its `[tracker.more_than_tv]` section as an inert block that the app never reads or rewrites, and a stale `MoreThanTV` entry in the tracker order or the last-used image hosts is ignored on load. Delete the section by hand if you would rather not leave its saved credentials on disk.

## [1.1.2] - 2026-08-10

### Changed

- Aither, LST and ReelFliX now send the title with its punctuation intact. Their enforced formats opened with `{title_clean}`, which runs the global title-clean rules, and the packaged rules replace every non-alphanumeric character with a space, so `Alice & Bob: A Tale - Part One` reached those trackers as `Alice and Bob A Tale Part One`. The enforced formats now use `{title_exact}` and `{episode_title_exact}`, with colon handling set to Keep. Three consequences:
  - Titles change on these three trackers for every user, not only those who had set an override. Colons, hyphens, apostrophes and ampersands now appear where they previously became spaces.
  - Titles are no longer folded to ASCII, so accented and non-Latin characters reach these trackers as the metadata source spells them. Characters that are illegal in a filename are no longer stripped either, since a tracker title is not a path.
  - Episode titles keep their punctuation apart from a colon, which `{episode_title_exact}` still replaces with a space.
- Renaming is unaffected. Filenames and season-pack folder names still use `{title_clean}`, so they keep the stripped, dotted form.

## [1.1.1] - 2026-08-10

### Changed

- LST and ReelFliX now use the same enforced release title format as Aither. ReelFliX previously had no enforced format; LST's was incorrect, using `{edition}` where it should use `{cut}` and a flat audio token with no Atmos handling. Four consequences for existing users:
  - ReelFliX movie titles change for every user, not only those who had set an override. ReelFliX had no enforced format before, so its titles came from the user's global movie template; an enforced token now governs instead.
  - LST movie titles change. `{cut}` is a subset of `{edition}`, so marketing editions (Remastered, Criterion, Special, Collectors, Deluxe, Limited, Ultimate, Uncensored) no longer appear in the title, and neither does any other edition text NfoForge can't classify as a Cut, including a manual edition override that matches no known cut. The audio token also changes, from `{audio_codec} {audio_channel_s}` to `{audio_codec_no_atmos} {audio_channel_s} {atmos}`, which reorders Atmos releases: `TrueHD Atmos 7.1` becomes `TrueHD 7.1 Atmos`.
  - Series titles change on Aither and LST. Both trackers enforced a movie title but not a series one, so series uploads used the global series template. They now use the tracker's enforced series format.
  - ReelFliX's saved title override was being used and no longer is. LST's was already ignored before this change, since LST already dictated its own title format, and is now hidden from the settings page as well. Both stay in the config file rather than being deleted.
- Jobs saved before this release upload the titles stored with them. Saved jobs are snapshots by design; re-run from the wizard to pick up the new format.

### Fixed

- Trackers that hand out no announce URL are now fully supported. A growing number of UNIT3D trackers (LST among them) issue none, stamping their own into the torrent they return on upload. Two things got in the way:
  - Torrent creation with mkbrr refused outright, reporting `mkbrr failed: Cannot create a torrent without a tracker announce URL (falling back to torf)`. The upload still worked via the fallback, but the red error was alarming and the fast hasher was skipped. mkbrr's `--tracker` is optional, so the flag is now simply omitted.
  - When a torrent was cloned for a second tracker, a blank announce URL left the base torrent's announce in place, so the tracker received a torrent pointing at whichever tracker was hashed first. The announce is now cleared instead.
- Season packs were rejected by every UNIT3D tracker (Aither, LST, HUNO, DarkPeers, ShareIsland, UploadCX, OnlyEncodes, Blutopia, Seedpool, UTP, Yu-Scene, FearNoPeer) with an error about a missing episode number. UNIT3D requires `episode_number` on every TV upload and expresses a pack as episode `0`; NfoForge was omitting the field entirely for packs.
- Absolute-numbered anime could upload mis-categorized as a special. When a release had no episode mapping to fall back on, filenames like `Anime.Title.-.087.1080p...` were read as season 0 (the leading zero of `087`), which UNIT3D files under "Special 87". Season 0 is now only accepted when the filename actually names a specials season, so a genuine `S00E03` release is unaffected.
- A release whose season or episode number could not be determined — absolute-numbered anime, or a date-based episode like `The.Daily.Show.2024.01.15...` with no episode data to map against — reached the uploader with the fields silently dropped, and the tracker rejected it. The Series Match page now refuses to advance and names the missing value, with a backend guard covering the paths that skip that page.
- When only some of the season/episode data was mapped, the filename-parsing fallback appended its own guesses on top of the mapped values, which could widen a pack's season range beyond what the user chose.
- The series settings page let users edit and save title overrides for trackers that dictate their own title format, including ones that ship no packaged series format at all. Those values were never used. The page now locks every such tracker: Aither and LST show their enforced series format read-only, matching the movies page; the rest show a locked, empty field, since they enforce no series format and the global series format applies instead.

## [1.1.0] - 2026-08-09

### Added

- Support for trackers:
  - HDB
  - Blutopia
  - SeedPool
  - UTP
  - Yu-Scene
  - FearNoPeer
- image hosts:
  - OnlyImage
  - Pixhost
  - Lensdump
- Added tracker format policy for titles:
  - MTV, TL, Aither, Huno, LST, DarkPeers, ShareIsland, UploadCX, and OnlyEncodes
- New **file token**s:
  - `{cut}`: subset of `{edition}` providing only **cut** editions
- Saveable jobs. The process page now offers **Save Job** alongside Process, storing a fully configured upload (media, metadata, screenshots, trackers and their image-host choices) as JSON under `<working directory>/jobs`. **Jobs** on the start page opens the saved-job window; picking one restores it and jumps straight to the process page, ready to upload. The saved-job window filters, sorts, shows what a job contains, and builds the queue as an explicit ordered list. Saved jobs keep their own MediaInfo so restoring never re-reads the source file, and duplicate checks still run at process time rather than at save time, so results are never stale.
  - When a run ends with trackers that were never uploaded -- a tracker that was down and got skipped, or trackers left unprocessed after cancelling -- NfoForge offers to save just those as a new job. Only trackers whose upload provably did not reach the tracker are included, so a deferred job can never re-upload something that already went out. The titles and NFOs from the run are saved with the deferred job, including overview edits, so it uploads exactly what was prepared.
  - Jobs record the config profile they were built under. Jobs belonging to other configs are still listed, but greyed out and only openable via **Switch profile and load**, since resuming under a different config would silently use its credentials, templates and per-tracker settings. Loading also warns when the active config has a job's tracker disabled or is missing an NFO template it needs.
  - Each job is a self-contained folder holding its own screenshots, MediaInfo, NFOs, and a copy of the generated torrent, so a saved job keeps working after the working directory is cleaned up and deleting a job reclaims exactly what it was using. Resuming reuses all of it: screenshots already uploaded are not sent to the image host a second time (while the tracker's image host is unchanged), MediaInfo is served from the stored OLDXML and text dumps rather than re-reading the media, and the torrent is cloned instead of being re-hashed. A saved torrent is only reused when every file it covers is unchanged, so editing one episode of a pack sends the run back to hashing.
  - **Prepare && Save Job** on the process page runs everything except the upload itself -- image uploads, torrent, titles and NFOs -- and saves a job that only needs uploading. Running a prepared job asks nothing: prompt-token answers and any edits made in the overview dialog are saved with it, and its NFOs are uploaded exactly as prepared rather than regenerated. If an NFO template is edited afterwards, loading the job says which one changed, since the saved NFO is what will actually be sent.
  - A **job queue**: select several prepared jobs on the current config and upload them one after another. Only prepared jobs qualify, since anything else would stop at a prompt there is nobody to answer. A job is skipped and left saved for review when its duplicate check finds something _or_ when that check could not complete -- unverified is treated the same as found, since the queue has nobody to ask what the interactive flow asks. Once a job has uploaded, the trackers that went out are removed from it, and a job with nothing left is deleted, so re-running a queue does not re-upload what already landed -- short of that bookkeeping update itself failing, which is logged and leaves the job to try again next run. A tracker that fails is retried automatically and then passed by without blocking, and no single job failing stops the ones behind it.
- Plugins:
  - Added optional post-upload plugins. Processors run once per tracker after that tracker's upload and torrent-client injection finish (or fail), reporting one of four outcomes (success, upload failed, injection failed, skipped) with a scrubbed error message when applicable.
  - Added optional image host uploader plugins. A plugin can contribute a custom screenshot upload destination, selectable per tracker as **Plugin** alongside the built-in hosts, without needing its own entry in Settings -> Image Hosts.
  - Added optional duplicate-checker plugins. A plugin can supplement the built-in per-tracker dupe search with results from an additional source (e.g. a private cross-tracker database); results are merged into the existing dupe-check log and never block or auto-skip an upload.
  - Added optional custom edition/cut contribution plugins. A plugin can extend the closed `{edition}`/`{cut}` detection table with its own recognized phrases, each flagged as Cut or Edition-only the same way the built-in entries are.

### Changed

- Aither title format now uses `{cut}` instead of `{edition}`
- The working directory is now organized into subfolders: generated artifacts (screenshots, torrents, NFOs) go under `processing/` and saved jobs under `jobs/`. Settings -> General **Clean Up** empties everything except `jobs/`, so housekeeping can no longer delete saved work, and its size readout now reports only what it can actually reclaim. Run folders left at the root by earlier versions are still cleaned up, so no manual migration is needed.
- Update dependencies:
  - Platformdirs

### Fixed

- Disc detection bug in all UNIT3D trackers, PTP, and BHD

## [1.0.0] - 2026-08-04

### Added

- Real-time token example updates in Movie Management settings when Global Management settings change (title clean rules and video dynamic range).
- Added new settings tab **Global Management**. This tab will hold global rename settings for both Series/Movies.
- Tokens:
  - **FileTokens**:
    - `{original_title}` - Original title from the transformed metadata payload or TMDB.
    - `{original_title_fallback_title}` - Original title with a fallback to {title}.
    - `{original_title_fallback_title_clean}` - Original title with a fallback to {title_clean}.
    - `{original_language}` - Original language (English).
    - `{original_language_iso_639_1}` - Original language (EN).
    - `{original_language_iso_639_2}`- Original language (ENG).
    - `{release_date}`- Release date (movies - UTC).
    - `{air_date}`- Air date (series - UTC).
    - `{season_number}`- Season number (1, 2, 3, etc.).
    - `{episode_air_date}`- Episode air date (UTC).
    - `{episode_number}`- Episode number (1, 2, 3, etc.).
    - `{episode_number_absolute}`- Episode number (1, 2, 3, etc.).
    - `{episode_title}`- Title parsed from media databases with minimal formatting.
    - `{episode_title_clean}`- Clean title parsed from media databases.
    - `{episode_title_exact}`- Title parsed from media databases with no modifications.
    - `{audio_codec_no_atmos}`- Audio codec with Atmos removed (TrueHD).
    - `{atmos}`- Returns 'Atmos' if Atmos was detected.
  - **NfoTokens**:
    - `{total_seasons}`- Total seasons in series.
    - `{total_episodes}`- Total episodes in season/series.
    - `{episode_mediainfo}` - Synopsis of all episodes mediainfo.
    - `{episode_metadata}` - Synopsis of all episodes metadata.
    - `{episode_metadata_mediainfo}` - Synopsis of all episodes metadata + mediainfo.
    - `{media_type}`- Media type (Movie/Series).
    - `{is_anime}`- Returns 'Anime' if the release is anime.
- Built **Series Mapper** _(for series)_:
  - New widget that will allow the user to match their episode(s) with aired, dvd, or absolute data parsed from **TVDB**. This data will allow NfoForge to accurately rename/manage files throughout the rest of the work flow.
  - New wizard page for the user to access this during the workflow.
- Support for plugin **filters** and **functions** for flat strings _(no documentation yet on this https://github.com/jesterr0/NfoForge/issues/97)_.
- Built a dialog crop widget that wraps the existing crop widget.
- Rename Preview dialogue:
  - Pops up to preview the renamed folder(s) and file(s) showing a **diff** in red/green colors.
  - Gives the user a chance to confirm the rename or go back and make changes.
- ImageViewer widget now has a draggable splitter, this way the user can resize/collapse the log/image portion of the widget.
- Series support during flow to handle mapping/renaming
- Now checks tracker health before attempting to upload
- Template editor now highlights tokens that will not resolve when the template renders. The highlight color is configurable in Settings > Templates, and the save status tip reports how many were found.
- Implemented torrent upload retries with user control.
- Add ability to set file save location when adding a torrent to qBittorrent.
- Added a pre-upload wizard page that combines smaller wizard pages into one.
- Added a versioned, typed plugin API with stable plugin IDs, local `nfoforge-plugin.toml` manifests, and installed-package entry-point support.
- Added optional metadata-transformer plugins. Transformers receive an isolated copy of the completed media-search payload; valid results are applied atomically and failures fall back to the canonical TMDB metadata.
- TMDB metadata search now uses the bundled API v3 key and no longer requires users to configure or store a TMDB credential.
- Added a dedicated **Plugins** settings tab for enabling plugin execution, selecting each single-provider capability, and inspecting loaded, failed, or configured-but-unavailable plugins.

### Changed

- Re worked input pages completely
- Template management widget delete button now requires a confirmation before deleting a template.
- Sandbox changes:
  - Rebuilt the input for sandbox, it is now a _mini wizard_ that works very similarly to the normal work flow. For series we needed more widgets to gather input from the user, so this allows a nice easy to use flow for the user.
  - When the user is opening a series, the user will now see **Series Episode Matcher** page, to allow them to confirm/match their episodes with TVDB data.
- Token changes:
  - `{movie_title}` has been replaced with `{title}`.
  - `{movie_clean_title}` has been replaced with `{title_clean}`.
  - `{movie_exact_title}` has been replaced with `{title_exact}`.
  - All MediaInfo tokens have had the `mi_` prefix removed (e.g., `{mi_audio_codec}` is now `{audio_codec}`, `{mi_video_width}` is now `{video_width}`).
- FileTree widget changes:
  - Now display system icons before using any custom defined icons.
  - Massively optimized filetype detection.
  - Now properly clears item cache on reset (this wouldn't have caused any major issues).
- MediaInput wizard page has been been modified:
  - No longer considered **Basic** input, this wizard page will handle all inputs _(besides plugin wizard pages)_.
  - Can accept any input, single, comparison etc.
  - Added a new button to enable comparison mode:
    - This allows the user to open a **source** and click the matching file from the input file-tree below.
    - Allows **script** files _(.vpy, .avs, or .txt)_ files to be opened to read the crop for comparison image workflows.
  - Now tells how many files are being parsed when the user is clicking next in the status bar.
  - File tree now shows up regardless if it's a single file or directory input.
    - When opening comparison source file and the file tree only has **one** file in the tree, that file will be automatically selected.
- MediaInput backend has been reworked:
  - Now supports series.
  - Now utilizes async to parse MediaInfo of multiple files concurrently, this greatly speeds up read speeds for anything over a single file.
- Error dialog can now be maximized and grows to it's parent geometry on error.
- Movie management settings changes:
  - Example indentation has been adjusted.
  - Example input boxes are now frameless and set to readonly instead of disabled.
  - Modify labels.
  - Move example preview button to top right of controls box (removes multiple buttons that did the same thing for each example section).
  - Example mediainfo/file input info window will now be the exact same size as the parent when opened.
  - Colon replace drop downs now stretch to the width of the parent.
- Media Search changes:
  - For movies TVDB is no longer accessed.
  - Now returns **extended** data from TVDB's API for the series to the media search payload (useful for NfoForge internally/plugins).
  - Small optimization for un-needed calls to the API.
  - Added some logging for TVDB API related errors.
  - Now simply just says **Parsing metadata, please wait...** instead of **Parsing IMDB/TVDb...** since this is now dynamic based on media type.
  - TVDB failures can now be retried or bypassed for manual series mapping.
  - IMDb, TMDB, and TVDB IDs can be entered manually and are validated before lookup.
- Update niquests.
- All calls to mediainfo includes legacy stream data now _(to detect DTS core)_.
- Plugin controls have moved out of **General** and into the dedicated **Plugins** settings tab. Disabling external plugins now preserves saved selections while preventing local plugins and entry points from being imported at startup.
- Main window status label now updates with the current wizard plugin when selected.
- Crop Widget:
  - Improved script detection logic for AviSynth/VapourSynth scripts for manual crops.
  - Re-organized the widget to make things look nicer.
  - Added a description label.
  - Adjusted widget margins.
  - You can now pop out the text editor widget for the text input.
  - Text window is now read only.
- Plugin Changes:
  - Plugin API version 2 replaces the live metadata-transformer processing context with an isolated, typed context snapshot.
  - Plugins now export one `PluginDefinition` and use typed request objects for token replacement, pre-upload processing, and metadata transformation.
  - Plugin discovery and execution are centralized through `PluginManager`. One invalid plugin no longer prevents other plugins or NfoForge from loading.
  - Duplicate plugin IDs and conflicting Jinja/flat-filter contribution names are rejected instead of silently overwriting existing behavior.
  - Local plugin modules are loaded directly from their repository without temporarily modifying Python's global import path.
  - Metadata transformers receive an immutable context snapshot whose media-search reference is the same isolated payload supplied by the request.
  - Plugin selections are stored using stable manifest or entry-point IDs rather than display names. Config schema 4 resets legacy display-name selections so compatible plugins can be selected again explicitly.
  - Run state has moved off of `ConfigManager` and on to the `ProcessingContext` that plugins are passed. `config.shared_data` and `config.media_input_payload` no longer exist - use `context.shared_data`, `context.media_input`, `context.media_search` and `context.jinja_engine` instead.
  - `MediaInputPayload` no longer describes a single encode. `encode_file_mi_obj` has been replaced by `file_list`, `file_list_mediainfo` _(keyed by path)_ and `comparison_pair`, so a plugin can reach every file in a series pack rather than only one.
    - Input paths are **not** stable for the length of a run. The rename page renames the media and re-points `file_list`, `file_list_mediainfo`, `series_episode_map` and `comparison_pair` at the new paths. A plugin holding its own data keyed by an input path has to re-key it when that happens, or keep what it needs directly rather than looking it up again later.
  - `token_replacer` plugins are now called from the template preview as well as during processing using `TokenReplaceRequest`; its `preview` flag identifies preview rendering where screenshots have not yet been uploaded.
    - The preview only calls the plugin when the selected template belongs to exactly one tracker, which matches how processing calls it. A template shared by several trackers (or assigned to none) has its plugin tokens left as they are.
    - A plugin error during preview is now reported instead of discarded. **This affects existing plugins**: one that has always failed in the preview will begin surfacing that failure, where before it failed silently.
- Improved the visuals of tracker format override widget.
- File rename no longer happens during processing stage.
- Updated dependencies:
  - tomlkit
  - pillow
  - platformdirs
  - pyside6
  - psutil
  - aiohttp
  - qbittorrent-api
  - niquests **with speedups enabled**
  - regex
  - rapidfuzz
  - lxml
  - certifi
  - setuptools
  - urllib3
  - guessit
- Plugin load failures are collected into one startup warning and retained for inspection in Settings without disabling successfully loaded plugins.
- Checks for incompatible schema of configs on selection and allows the user to generate a new config if one is detected backing up the old
- New template button is now a drop down menu that allows the user to select a series vs. movies template for a basic default template designed for that media type
- Added early tracker UX guard
  - Series workflows disable known unsupported trackers: PTP and ReelFliX.
- Added BasedPyright static type checking for the application and tracked plugin examples
- Now supports latest deluge-web-client (=>2.x.x)
- Remove support for PTPIMG
- Optimized UNIT3D torrent re-download with regression testing
- Properly detect and pass anime to TorrentLeech
- Block/stop processing when media search is unavailable due to network issues/no internet
- Handle where guessit can return two titles causing a runtime error with specific filenames
- Added typed configurations for qBittorrent, Deluge, rTorrent, and Transmission
- Improved the splash screen
  - Startup time is a tad quicker
  - The **Continue** button has been changed to a check icon
  - Added a **Cancel** button that is an icon of X (to close the application instead of choosing a config if desired)
  - Now opens up on your active monitor and falls back to the primary monitor
  - Attempts to raise above all other windows on launch
  - All buttons now use pointed hand cursor
  - Config selection/button control has been moved to the bottom above the status bar
  - Can now use arrow keys/enter key to accept current config
  - Will now remember last used config (best effort only, on failures it just defaults to the first config)
- Now logs all other QT messages to debug logging
  - Program will look for a .env file beside executable/start_ui.py that accepts **LOG_LEVEL** \*(mainly used for debugging QT errors in dev)\_
- All console logs (when program is ran in **debug**) will be output to stdout
- Defensively handles log files clean up and is best effort (will log if any issues arise when attempting to clean up old runs)
- Cached some lookups that are repeated during file processing that could spam logs with Resolution information when debugging is enabled.
  - This should speed up the TokenReplacer ~30% when doing multiple files at a time.
- Now caches the last ten encode indexes when using comparison image generation via FrameForge in the users temp directory (default in appdata if not defined)
  - No longer generates indexes beside encode file with using FrameForge
- Re-designed UI for tracker settings
  - Much cleaner split panel view
  - You can still set the priority of the tracker upload order by dragging them (priority is greatest from top to bottom)
  - Wizard flow will also use this as well
- Re-designed UI for client settings, works the same as the new tracker settings UI (minus the re-order)
- Media search now uses guessit only instead of older deprecated search code
  - Cleanly detect the title from series based off of the input with weights vs just a generic folder or top level file read

### Fixed

- TokenTable widget labels had the wrong weight of bold.
- UploadCX payload was assigned to the wrong payload _(wouldn't have actually bothered the end result)_.
- Potential error reading audio track layouts with a core.
- Properly catch/handle errors when loading the program when a plugin wizard page threw an error.
- Fixed config round-trip bug for qBittorrent super_seeding
- Properly check for hostname before initialization for Transmission
- Check instance of object before stripping it for save directory/label in Transmission
- Properly check for hostname before initialization for Deluge
- Check instance of object before stripping it for save directory/label in Deluge
- Image subtitle size above 2160p would result in no image subtitle size
- Issue with FFMPEG drawtext filter on basic comparison images.
- Incorrectly showing image generation complete on failed image generation
- Could incorrectly parse IMAX from titles such as 'climax'
- Prevent tracker credentials from reaching logs, retry dialogs, and process error output.
- Series episode renames now render filename and MediaInfo tokens from each episode instead of reusing the first file in the pack.
- Plugin flat filters now apply consistently to runtime filenames, series folder names, tracker titles, and qBittorrent save-path templates as well as Settings previews.
- Empty or failed generated rename names are rejected before a rename plan is created.
- Rendered filenames are sanitized for Windows path rules, and cross-folder rename previews now show their full paths.
- Metadata transformer payloads are fully validated and copied before commit, preventing invalid or uncopyable results from partially replacing canonical TMDB metadata.

### Removed

- `{movie_full_title}` has been removed (`{title_exact}` token replaces it).
- Movie settings page no longer has controls for clean title token and dynamic range control (this is now handled in Global Management).
- Advanced Input page _(existing functionality will still exist in the **Input** page)_.
- General settings source/encode extension filter control has been removed.
- Unused fonts that was included in the bundled runtime
- Removed direct IMDb scraping and the **cinemagoer/imdbinfo** dependencies. TMDB now supplies fallback metadata when no external transformer is configured.
- Removed the legacy `PluginPayload`, plugin registry, and metadata-provider contracts. Local plugins now require a manifest and the typed `PluginDefinition` API.

## [0.8.14] - 2026-2-21

### Added

- Add super seeding mode option for qBittorrent client (@yammes08).

### Fixed

- MoreThanTV release group parser for tags could sometimes include extra information.
- Prevent mi_video_dynamic_range token from appending PQ to HDR formats (@yammes08).

## [0.8.13] - 2025-10-26

### Changed

- ReelFliX domain change.

## [0.8.12] - 2025-10-16

### Added

- Massively improve resolution detection (@yammes08).

### Fixed

- Fixed DDP naming (@yammes08).

## [0.8.11] - 2025-10-11

### Added

- Localization override for rename/encode wizard (yammes).
- BHD edition support (yammes).
- Streaming optimized toggle for BHD uploads (yammes).

### Fixed

- Audio channel spacing/characters for BHD (yammes).

## [0.8.10] - 2025-09-01

### Changed

- Now downloads the torrent after upload for **UNIT3D** trackers. This is now [required on v9.1.6](https://github.com/HDInnovations/UNIT3D/pull/4910).

## [0.8.9] - 2025-08-19

### Added

- **FFPROBE** detection. While NFoForge doesn't really _need_ this to function, this will be nice for users to utilize in a plugin and detection can be handled by NfoForge.
- Added informational hover labels to each dependency.
- Now supports conditional prompt tokens.
- In template sandbox mode a new button menu has been added and will be visible when a source is loaded. This allows the user to clear the input or clear the input and tokens without leaving this screen. This way they can test multiple inputs/configurations more easily.
- Rename window auto detects remux now.
- TokenReplacer detects rather or the token **{mi_video_codec}** should be H.264, x264, or AVC (and HEVC equivalents now) intelligently.
- Added some more plugin functionality _(documentation for plugins doesn't exist right now, this will come in the future)_.
  - Added `ask_thread_safe_prompt`, `ask_thread_safe_multi_prompt` and `ask_thread_safe_custom_prompt`.
    - These are helper functions that can be called from any where in the program, other threads, or multi processes and safely talk to the GUI (ideal for plugins).
  - Built new plugin base `PluginPromptDialog` for `ask_thread_safe_custom_prompt`.

### Changed

- ImageViewer check button background now changes to green when required selected images are met.
- ImageViewer buttons cursor are now pointing hand cursor for the mouse.

### Fixed

- ImageViewer error when moving images starting at index 0.
- An issue bug for flat strings when using **opt**, this would have gave duplicate optional values.
- An issue in rename window for jinja added globals.
- Rename window remux checkbox was disabled on UHD BluRay quality selection.
- BeyondHD dupe checks for directories has been fixed.

### Removed

- Jinja changes.
  - Block, variable, and comment control.
  - Line statement prefix and line comment prefix.
  - All of the above added un-needed complexity that > 99% of users would never customize and this allows me to use add custom logic/tokens/unit tests easier.

## [0.8.8] - 2025-08-15

### Added

- MediaSearch missing inputs that are required now flashes yellow if missing.
- Advanced input wizard page now flashes yellow for missing input(s).
- Parse series from TVDB to get metadata as needed (full series support is not in the program yet).
- Config selector on splash screen if there are 2 or more user configs available for easy selection.
- Added a new checkbox to **Enabled Prompt Tokens on Preview in Sandbox**. This will allow the user to control rather or not they will be prompted while testing their templates by prompt tokens.
- UI scaling.
  - Added UI scaling spinbox in **Settings -> General**.
  - Can now modify scaling on the fly program wide with hotkeys.
    - **CTRL and +** zooms in.
    - **CTRL and -** zooms out.
    - **CTRL and 0** resets zoom to defaults.
    - Config is automatically updated after a couple seconds of using the hot keys.

### Changed

- Template sandbox mode changes.
  - Improved syntax error line detection in templates.
  - Directory button is now visible in the input.

### Fixed

- User could save their previewed template in sandbox mode, overwriting their template. Now automatically unchecks the template on save.
- Break up tooltip that was too long.
- A bug when the user saved any changes in Config that would break **user plugin functions**.
- ShareIsland default torrent source was **wrong**. You should modify this yourself and set the torrent source to **ShareIsland**. _Alternatively, you can reset the entire config if you desire._
- Dupes we're not be accurately detected for numerous trackers since **v0.8.0**.
- Alignment of widgets on sandbox input window.

### Removed

- Un-needed print statement in code base.

## [0.8.7] - 2025-08-14

### Added

- Ability to sync images in **Basic Comparison** screenshot mode.
  - Sync tab to image viewer.
- TMDB language settings.
  - Smart Language Selection: Added comprehensive TMDB language support with 69 languages including regional variants (en-US/en-GB, es-ES/es-MX, zh-CN/zh-TW, etc.).
  - Automatically uses original titles when user's language matches the movie's original language (e.g., Italian users get authentic Italian titles for Italian films).
- New FileToken **{mi_video_format}**, returns the video format e.g. HEVC, AVC, MPEG Video.

### Changed

- Massively improved the auto crop detection logic.
- Image generation for **Basic** and **Basic Comparison** modes have been re-worked.
  - For basic and basic comparison image generation we're looking at about a **80x** speed up for image generation.
  - Brings VC-1 image generation up to speed with other codecs.
- Now automatically de-selects preview on template tab if we're swapping tabs in settings.
- Optimized API calls to TMDB.
- No longer overrides TMDB title with IMDb.
- Improved speed of metadata initial search speed by around 70%.
- IMDb ID isn't parsed until the user selects a title now (massively reduces requests for each title).
- MediaSearchPayload now includes essentially **all** tmdb data from the api for the user to utilize in their templates if needed.

### Fixed

- Edge case where sync images could be out of sync in the ImageViewer Sync tab.
- Auto crop could fail in certain circumstances.
- Bug when working with VC-1 files and generating images due to auto crop and basic comparison mode.
- Media search bug when stripping text is fixed.
- Bug for template validation when it comes to Unit3D trackers.

## [0.8.6] - 2025-08-12

### Added

- Support for new trackers.
  - ShareIsland
  - OnlyEncodes
  - UploadCX
- Opt-in mod queue for ReelFliX and Aither.
- Flat string filters for filenames/titles.
- Added a new FileToken **{mi_audio_language_all_full}**.

### Changed

- MoreThanTV and PassThePopcorn TOTP input changes:
  - Label has been been changed to be more descriptive.
  - Label and input now has a tooltip.
  - If **TOTP Secret** is not provided the user will now be prompt during processing for their timed one time password.
- Process progress bar will now be displayed as busy if progress is at 0 when sent. Once above 0 progress is handled as before.

### Fixed

- Default override title token for LST, darkpeers, and Aither.
- Remove message that would output a repeated string for each tracker in the process log output.
- Only show update message if there was updates by the user during the overview prompt during processing.

## [0.8.4] - 2025-08-09

### Added

- Added support for prompt tokens.
- Docs for prompt tokens.
- Overview Prompt
  - Added checkbox in settings -> general to toggle overview prompt during processing.
  - Now prompts the user with the full generated NFOs and tracker titles so they can view them and make final edits if needed.
  - Added docs for overview prompt.

### Changed

- Media search window in sandbox mode is opened the same size and position as the main parent window.

### Fixed

- Theme swapper now de-registers widgets as they are destroyed automatically.

### Removed

- Overview page has been removed and related docs.

## [0.8.3] - 2025-08-04

### Added

- The start to proper documentation [here](https://jesterr0.github.io/NfoForge/).
- On process page a new button to view current working directory after processing will appear.
- Added min/max required screenshots/sets.
  - Settings window now has two spinbox's to set min/max screenshot requirements.
  - ImageViewer has been upgraded to allow max screens.
- Added attributions for TMDB and TVDB in the docs/about page.
- Added clickable links to Documentation (online and offline).
- Process process dupe changes:
  - Now logs duplicate check errors.
  - If dupe check worker completely fails, a prompt comes up asking the user if they'd like to continue with uploading. If the user selects yes, NfoForge will continue to upload on next wizard click, if the user selects no they can attempt to check for dupes again.
  - If dupe check fails for a specific tracker (or multiple), each are now displayed and logged to console. NfoForge allows the user to continue uploading at this point, displaying the error on the output window.

### Changed

- Added qtawesome to Thanks and Credits in about page.
- H-lines are a bit wider in about page.
- Movie Rename page release group entry is now part of the override tokens.
  - You can now modify this in both the token override section of the window as well as the release group entry _(these fields will stay in sync when edited)_.
  - For auto detection of input release group you should keep the release group entry blank.
  - You need to use the token **{release_group}** for this functionality to work _({:opt=-:release_group})_.
  - Updated tooltips for release group widgets.

### Fixed

- System bell ringing when using sandbox mode.
- UI bug where the process page progress bar could still exist when clicking start over after processing jobs.
- Creating a new template during during the flow of the wizard the process page would not load the new templates without restarting the program _(This did not affect uploading, just writing the generated NFO to disk)_.
- Overview page now shows all generated NFOs (regression in v0.8.0).
- Override panel isn't reset in rename window properly.
- **movie_clean_title** defaults have changed, preventing output from `St. Elmo's` from becoming `St. Elmo s`.
- Movie Rename page having an error on reset in certain circumstances due to signals still being fired off.
- There was no way to modify release group on filename.
- Override tokens in the Movie Rename page now respects **:opt=x:** properly.
- A bug when selecting your torrent client that would pop up (and still work).
- A bug on linux causing issue with starting the application.

### Removed

- Required selected screenshots (replaced see Added).
- Requirement for TVDB Api Key (still gets metadata from TVDB).

## [0.8.2] - 2025-07-28

### Changed

- Process window is now supports 2 decimal precision.
- TorrentLeech title naming scheme is now enforced, added defaults to the override.

### Fixed

- Media search window was not showing in the last release (not getting IMDb/TMDB metadata).
- **movie_clean_title** wasn't working properly to remove all tokens. If you have made modifications to his, you should reset it to the new defaults and re-add your modifications.

## [0.8.1] - 2025-07-27

### Added

- Added Working Directory input (general settings).
- Added button to open current working directory in file explorer across Win, Linux, and Mac.
- Added option to prevent parsing of input file attributes (REMUX, HYBRID, PROPER, and REPACK) in the movie settings tab.
- Added example file input and mediainfo window in the movie settings tab to show the raw data of how the examples are being generated.
- New tokens (**hybrid**, **localization**, and **remux**).
- Rename window has been completely reworked.
  - Now uses tokens instead of hierarchy, this is superior to the older method and allows greater user customization where they want this input.
  - Added some new default **Repack Reasons** in the drop down menu.
  - Updated default **Repack/Proper** reason placeholder.
  - Added a new section to over ride the token string, toggled via a checkbox.
  - Added a new button that opens a pop up window to show the user all the potential **FileTokens** they can use in their override string, where they can click to copy/search.
  - Added a **REMUX** checkbox (if the token exists in the string it'll fill the remux token).
  - Added a **HYBRID** checkbox (if the token exists in the string it'll fill the hybrid token).
  - Options portion has been put in a scroll area to allow more widgets.
  - All combo boxes (drop down menus) mouse wheel has been disabled as to not accidentally change while scrolling the new scroll window.
  - **Output can no longer be edited directly, you must use the override token area above and edit each value as needed**.
  - When the **Value** is edited in the **override** section, if the **same** token in a corresponding **title token** exists it will also be updated.
  - Added a new **quality** selection box, this box will **override** the **source** token if utilized. It's automatically detected and set on initialization of the rename page.
  - New validation to ensure the user isn't blatantly using an invalid quality to resolution.
- Added support for **user tokens**.
- Added new **Settings** tab **User Tokens**.
  - Can now add **custom** user tokens for both **FileTokens** and **NfoTokens**.
  - Tokens must be **prefixed** with **usr\_**, all **lowercase**, and **underscores**.
  - **Duplicate** tokens are ignored, only the **last duplicate** token will be accepted.
  - Includes a button to to expand the editor for longer/multi-line tokens.
- **TokenReplacer** engine has been improved.
- Added a new special NfoToken **release_notes**.
  - This token works similar to the other NfoTokens.
  - Added a new wizard page called **Release Notes**, this page allows you to add, delete, edit, manage as many **notes** as you want and label them what ever.
  - Each time you utilize the work flow, you can set the type of release notes you want sent to fill the token **release_notes**.
  - Updated default template for new nfo templates to include a if block for **release_notes**.
  - Added a new variable to the **SharedData** called **release_notes**, that can be overridden in a plugin.
- **Directory** support has been officially added and tested.
  - You can now open a directory in **Basic** mode, this will be good for structures that have a top level folder and file(s) inside.
  - During **rename** on the **process** page the **top-level folder** that was opened will be renamed at the same time as the file.
  - The largest file with the **supported selected suffix (.mkv/.mp4)** will automatically be detected as your **media file**.
  - You can open a file/directory via drag and drop or by using the dedicated buttons.
  - If the file is a directory you'll see a new **file tree** appear, showing the files that will be utilized.
  - Program now displays current size of working directory on status bar 3.5 seconds after launch.
  - Added a delete button to clean up working directory in the settings tab.
- Added support for torrent generation with **mkbrr**.
  - Added support in the **Dependencies** settings tab modify the path to mkbrr if needed.
  - Torrent generation will now **default** to **mkbrr** if it's available, but will fall back to torf as needed or on failure.
  - As of now **mkbrr** will not be bundled with NfoForge on Windows. However, if desired it'll look for **mkbrr** on the system path or in NfoForge's `runtime/apps/mkbrr/*` if you decide you want to bundle it.
  - Added toggle to prioritize torrent generation with **mkbrr** if exists/enabled.
- Added support for **DarkPeers**.
- Added prompt if user opens URLs or image files to be utilized asking if they are comparison images.
- Added new **screenshot comparison tokens** _(they are available as long as the user used comparison images via generation or input)_.
  - Added new token **screen_shots_comparison**.
    - The user is still responsible for the comparison tags in their templates, this only outputs the raw image URLs in the correct format.
  - Added new token **screen_shots_even_obj**.
    - Returns an iterable of even screenshot objects that have **x.url** and **x.medium_url** _(both are not guaranteed so check them with an if statement)_, the user can display it/iterate it in what ever way they desire via the template engine.
  - Added new token **screen_shots_odd_obj**.
    - Returns an iterable of odd screenshot objects that have **x.url** and **x.medium_url** _(both are not guaranteed so check them with an if statement)_, the user can display it/iterate it in what ever way they desire via the template engine.
  - Added new token **screen_shots_even_str**.
    - Returns an iterable of even strings (source).
  - Added new token **screen_shots_odd_str**.
    - Returns an iterable of odd strings (encode).
- **pre_upload_plugin** now has access to the callable **progress_cb** in the process window. It expects a **float**, if this will allow the user to utilize the progress bar in their program.

### Changed

- Upgraded PySide6 to 6.8.3 (tried to go for latest version but there was some minor graphical issues with images).
- Upgraded from requests to niquests.
- Built in plugin descriptions are more descriptive (thanks yammes).
- Slightly organized general settings tab.
- Basic/Advanced inputs now sets working directory sub folder name based on inputs for rest of programs control flow.
- Basic input now always accepts a folder or a file without needing toggled in settings.
- Improved error handling of token replacer backend.
- **Template Settings** token child window will now automatically be closed when closing settings or navigating to a new settings tab.
- **Major** token **mi_video_dynamic_range** changes (thanks yammes):
  - Built a new widget in the **Movie Settings** tab that allows the user fine grained control over how it works.
  - Set which resolutions this token will be active in (720p, 1080p, 2160p).
  - You can set which HDR types will be returned.
  - You can adjust custom strings that will be used when they are returned for each HDR type.
- TokenTable in edit mode is not organized a bit better with h-lines.
- Massively improved edition detection from filename in rename window.
- **Basic Input** page will now flash yellow to alert the user when the user attempts to press **Next** with invalid/missing inputs.
- **Overview Page** file tree widget now auto expands upload loading files.
- **Process Page** log area has been re-worked with rich text. Utilizing emojis and html/css to make things look a bit nicer overall.
  - Detected **duplicates** now have clickable links right from the **log window**, that will open your default browser to navigate to if desired.
  - Emojis for status column.
  - Better organization/separation for different steps in the window.
- Improved settings tabs layout.
- All image host uploaders now log retries.
- **Overview** page initialization is now handled in a threaded worker, to keep the UI smooth while it's handling longer loading NFOs/plugins.
- Improved icons across the whole program (less dependencies to package in the runtime folder).
- Process window log window is scrollable during processing now.

### Fixed

- Don't send TVDB ID to Unit3d trackers if media type is not series.
- Error when image generation is disabled.
- Built in editions in rename window could be duplicated with specific formatting.
- Wrong svg icon on advanced input for the buttons.
- Fixed about tab copy to clip board buttons not working.
- Token **mi_audio_bitrate** would return no results.
- Rare issue that could happen if the token when was closed after copying data from it.
- Extra white space on some of the settings tab at the bottom of the window.
- TokenReplacer engine not replacing tokens when there was an unknown or invalid token in the user input.
- Depending on the vertical height of the parent window sometimes the **Process Page log** would not scroll all the way down when the progress bar was shown.
- Expired cookies on **TorrentLeech**, **PassThePopCorn**, **MoreThanTv** was not automatically being deleted and recreated as needed. Resulting in failed authentication.
- PassThePopCorn could upload with an invalid image format in some cases.
- Sandbox preview now properly uses dummy screenshots.

### Removed

- Remove Directory Input toggle in general settings.

## [0.7.4] - 2025-05-30

### Fixed

- Bug when parsing movie titles that are an audio codec (Opus 2025).

## [0.7.3] - 2025-05-11

### Added

- **LST** tracker support **thanks LostRager**!

### Changed

- In media search window each icon now will fall back to a text based search if the ID is missing.
- Updated aiohttp to 3.11.18.

### Fixed

- **Aither** uploading not working since adding TVDB support.

## [0.7.2] - 2025-4-07

### Fixed

- Console popping up in Windows during image generation.

## [0.7.1] - 2025-4-03

### Added

- Log final args for advanced image generation in DEBUG mode.
- Added the ability to control the Source subtitles for advanced frame generation.
- Added the ability to select the subtitle outline color for both comparison image generation modes.

### Changed

- Massively improved the automatic crop detection for comparison image modes.
- **Windows** updated included **FrameForge** to **1.4.0**.
- Minimum FrameForge version is now 1.4.0 for advanced image generation.
- MoreThanTv release title rules will now be enforced during upload regardless if the user specifies a different format.

### Fixed

- Issue where in some resolutions/crops NfoForge would fail to determine the correct automatic crop.
- Issue when passing manual crops to Advanced image generation could result in picture being out of frame.
- Issue with Automatic Crop would not work for basic comparison mode.
- Disabled crop would still crop for Comparison Mode.
- Crop correction in comparison mode was not working correctly.
- Potential None type error in MoreThanTv module.

## [0.7.0] - 2025-3-25

### Added

- Built a new widget that can scroll for very long error messages to replace the default unhandled error box.
- Logger will now log output to console if debug executable is executed.

### Changed

- Improve logging in the plugin loader.
- Use new error window widget to display unhandled errors.
- Now uses UV instead of Poetry.
- Logger starts in debug mode and is configured on first message via the users settings.

### Fixed

- Movie clean title table would not properly save/update user settings or defaults after being modified once.
- Subprocess windows executing in a new window on Windows.
- 'None' being added to each unhandled error exception output.
- Major bug when attempting to use **requirements.txt** on a system that didn't have Python installed.

### Removed

- NfoForge **no longer** looks for and installs requirement text files for packages. This is a breaking change but is required to properly ensure this works across multiple configurations.

## [0.6.4] - 2025-3-23

### Added

- Added new token **{mi_audio_channel_s_i}**, this token will provide raw channel output (6).
- Added new token **{mi_audio_sample_rate}**, this token will provide audio track #1's sampling rate (48 kHz).
- Added new token **{mi_audio_bitrate}**, this will provide audio track #1's bitrate (640000).
- Added new token **{mi_audio_bitrate_formatted}**, this will provide audio track #1's bitrate (640 kb/s).
- Added new token **{mi_audio_format_info}**, this will provide audio track #1's format info if available (Enhanced AC-3).
- Added new token **{mi_audio_commercial_name}**, this will provide audio track #1's commercial name if available (Dolby Digital Plus).
- Added new token **{mi_audio_compression}**, this will provide audio track #1's compression mode if available (Lossy).
- Added new token **{mi_audio_channel_s_layout}**, this will provide audio track #1's channel layout if available (L R C LFE Ls Rs Lb Rb).
- Added new token **{mi_video_width}**, this will provide video track #1's width (1940).
- Added new token **{mi_video_height}**, this will provide video track #1's height (1080).
- Added new token **{mi_video_language_full}**, this will provide video track full language if available (English).
- Added support for custom **jinja2 functions** and **filters**. You can take a look at the included example plugin on how to use them.

### Changed

- Modify the description of **{mi_audio_channel_s}**.

### Fixed

- Normalize super script (Title⁹ -> Title 9).
- Catch unexpected errors during template preview and reset the button preview button.

## [0.6.3] - 2025-3-18

### Added

- Support for numerous other **Edition** types.
- Now normalizes all editions to properly formatted edition types (Director's -> Directors Cut).

### Changed

- Renamed **Generate Screenshots** to **Enable Image Handling** in the screenshot settings.
- Now asks the user for manual MAL ID input if unable to detect and defaults to 0.
- Now asks the user for manual TVDB ID input if unable to detect and defaults to 0.
- **Edition** is no longer pulled from the **Source** if using a multi input profile.
- Improved **Edition** detection in the backend.

### Fixed

- Prevent error when unable to detect MAL ID when media type is Animation.
- Prevent error when unable to detect TVDB ID.
- MAL/TVDB links we're broken when clicking their icons.

## [0.6.2] - 2025-03-03

### Added

- Added required title override map (`\s` -> `.`) for **MTV**.

### Changed

- Updated pymediainfo to v7.0.1.
- **Generated** in **Optimize Generated Images** is now bold.
- **Convert downloaded and opened images to optimized PNG format** has been renamed to **Optimize Opened Images** with bold.
- **MoreThanTV** tracker over ride should now be **Enabled** by default (if this doesn't update your current config you should enable this yourself).
- Generated images from now on are automatically compressed.
- Adjusted the position of checkbox Optimize Generated Images` in the UI.

### Fixed

- Issue when optimizing images opened via **local files** or **URLs** _(not generated)_ where multiprocessing would hang during image optimization when the program was bundled into an executable.
- A bug that was always **optimizing** users images even if they had configured the program differently.

## [0.6.1] - 2025-02-21

### Fixed

- Bug that could happen if you created a **new** template for a tracker during the **Wizard** in the **Nfo Templates** page. The backend would fail to detect the **new** template.
- Fixed that was stripping unique ID out of mediainfo cleansed strings.
- An issue where reset button didn't work on tracker override character map.

### Removed

- Un-needed string conversions in unit3d backend.
- Tracker override config options.

## [0.6.0] - 2025-02-19

### Added

- You can organize your image URL formatting in "Tracker" settings PER tracker.
- Image generation Log widget now tells the user what "Mode" they are generating images in.
- Image page now supports opening .jpg/.jpeg.
- Image page can now accept raw urls in any format, html, bbcode, raw urls etc. It'll attempt to parse them and convert them automatically to a format the backend needs for processing.
- Can now download images from existing URLs and re-host as needed to image hosts of the users selection.
- Screenshots subtitle color can now be selected via the color chooser widget to the right of the label.
- Add basic ui validation to avoid saving image host data if there is missing data detected.
- You can now select which image host you'd like to upload to for which tracker on the process page.
- Added a right click context menu to the Tracker/Status tree widget, to set all image hosts at once.
- Added the ability to select dropped URLs for each tracker.
- ImageBox now retries with a delay if there is networking issues.
- Added support to set **{ screen_shots }** columns, column space, and row space PER tracker.
- Can now set desired order you'd like your tracker(s) to process in.
- Can now choose desired image host per tracker on the process page. (Can use right click to set ALL trackers to a specific image host)
- Now uploads to multiple image hosts asynchronous.
- Numerous optimizations and improvements.
- Can now open log file directory or current log file from the general settings page via two new icon buttons.
- Added the ability to set your subtitle color via an interactive subtitle picker.
- Add a Reset icon button to movie_clean_token table widget.
- Now passes a new arg to plugin `token_replacer_plugin` of **formatted_screens**.
- Now passes a new arg to plugin `token_replacer_plugin` of **format_images_to_str**.
- Now passes a new arg to plugin `token_replacer_plugin` of **tracker_images**.
- Added a checkbox in the **Screenshot** settings tab called **Convert download and opened images to optimized PNG format**. This checkbox is on by default, if enabled any provided URLs (going to an image host) or any loaded images will automatically be optimized/converted to PNG.
- **Optimize Images CPU Percent** spinbox, the user can select how many **threads** they'd like to allocate to optimizing images (default is 25%).
- Add support for plugins with the prefix of `plugin-`.
- **PTPIMG** support added.
- Added support to remember last used image host per tracker.
- Added support for tracker **HUNO**.
- Add new tokens `{tvdb_id}` and `{mal_id}`.
- Support to easily control the title token, colon replace, and a string replace (via regex) map system PER tracker.
- Added a new token `{frame_size}` for IMAX/Open Matte.
- Add token `{mi_audio_language_1_full}`.
- Add token `{movie_exact_title}`.

### Changed

- **Breaking config changes**, ensure you check all of your saved settings.
- Tracker settings (and all QTreeWidgets) no longer auto scrolls.
- During image generation the "Log" box now automatically scrolls to newest text.
- Image page has been completely re-worked.
- Tracker settings (and all QTreeWidgets) when expanded now scrolls much faster with the mouse wheel.
- Built a new image host interface to easily configure the settings of each host.
- Increased scrolling speed of the torrent client widget on expanded items.
- Set read only mode on screenshots subtitle color input box.
- Template sandbox mode/preview and Overview wizard page now shows Dummy screenshot data, since this is actually filled in the final process step.
- Removed the ability to highlight items in the tracker list box on the overview page.
- Trackers are now displayed in the order the user sets as the priority in the overview page.
- Can no longer manually type the hex color code for subtitle color, you must use the new subtitle picker now.
- Prevent errors when launching the program with _.TOML from the command line for --config _.TOML.
- **movie_clean_token** has some new default rules to handle comma/dash.
- Aither/reelFliX image width can only go as low as 300.
- **Compress Images** checkbox in **Screenshot settings** has been renamed to **Optimize Generated Images**.
- Images wizard page now displays a descriptive subtitle.
- Now automatically creates linked versions of images even if there is no medium/thumbnail urls.
- Locked columns/column space for PTP, they should stay at 1 since PTP doesn't support anything else.
- Checks PTPIMG is configured when enabling PassThePopcorn tracker, prompts the user to add PTPIMG API key.
- All image hosts now will attempt to retry uploads 3 times per image before failing.
- **Movies** settings tab has been completely reworked.
- **Movies** now supports separate filename and title tokens.
- **Movies** now supports separate colon replacement options for filename and title tokens.
- **Movies** examples are now built from real data (mediainfo, imdb/tmdb/tvdb).
- **TorrentLeech** uploader now supports including a title.
- **{releasers_name}** is now available as a **FileToken** now.
- **{edition}** token no longer includes IMAX and Open Matte (this is handled via the new token **{frame_size}**).
- Rename page now stores `frame_size_override` in the shared dynamic data payload.
- Releasers name if left blank defaults to Anonymous.
- Compiled NfoForge (Windows) FrameForge is now updated to v1.3.5.
- Updated dependencies requests, lxml, torf, psutil, aiohttp, semver, qbittorrent-api, regex, stdlib-list, jinja2, beautifulsoup4, rapidfuzz, ruff, and cython.

### Fixed

- Image page open image button icon was improperly sized.
- Issue where modifying the tracker order on the Process page would throw an error.
- Fixed incorrect frame shape/style on the client widget.
- Prevent error when launching program with `--config *.TOML` (capitalized ext).
- ImageBox returning improperly ordered images.
- ImageBox not returning all images after uploading.
- Capitalization of warning prompt in Template settings.
- **movie_clean_token** rules was not updating for the programs new defaults upon loading.
- **movie_clean_token** UI widget had a bug when selecting/deleting the top most item would result in a prompt to ask the user if they'd like to reset to default over and over again.
- Modifying tracker settings in the Tracker widget page will now update the Tracker widget in the Tracker settings tab.
- Bug when utilizing Plugin mode utilizing the built in Basic profile, could result in incorrect image generation being done.
- Wasn't updating tracker status to complete when we skipped upload but still processed the tracker in the backend.
- **Aither** tracker settings widget was displaying the wrong label for image width.
- Prevent colon replace combo boxes from scrolling with the mouse scroll wheel.
- Fixed a bug when trying to access data from the replace table widget that was empty.
- Tracker settings tab that prevented the widgets from expanding fully.

### Removed

- Image host selection is no longer in the General settings page.
- Image uploading is not done in the Image wizard page anymore.
- **Parse with MediaInfo** in **Movies** settings (this will always be done).

# Info

All notable changes to this project will be documented in this file starting with **0.6.0**.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
