# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Regular uploaders: people who already know trackers, NFOs and naming rules, upload often, and run their own copy of NfoForge. One person per install, on a Windows PC, a server or a NAS.

Their job is to get a finished release onto several trackers with the right title, NFO and screenshots for each, without mistakes and without doing the same work once per tracker. Speed and dense, exact information matter more to them than explanation.

Desktop is the main setting. Phone width has to work too.

## Product Purpose

NfoForge is a media upload assistant. Give it a path to a movie or series release and it works out the match, episodes, names, screenshots, torrent, NFOs and duplicates, shows the result for each tracker, and uploads it.

Success is a correct upload to every chosen tracker, where the user only had to look over the result and settle what NfoForge could not know.

## Positioning

- **See it all before it goes.** One page per release shows the exact title, NFO, screenshots and dupes each tracker will get. Nothing is sent and no file is renamed until Upload is pressed.
- **The user's own output.** File names, titles and NFOs come from a token system and Jinja templates, per tracker, not from a fixed format.
- **Plugins and group tooling.** Plugins, private plugin repositories and group sites let a group build in its own rules without changing NfoForge.
- **Page and command line alike.** The browser, the command line and Docker share one workflow, the same profiles and the same saved jobs, unattended runs included.

## Operating Context

- Served by `nfoforge serve`, on the user's own machine or network. The login is optional. Files are picked from the server's folders, not uploaded from the browser.
- The page has Upload, Releases, Presets and Settings, and Claims when a group site is set up. A release has a page of its own with three sections: Release (is it the right thing), Presentation (does it look right) and Trackers (where does it go).
- Work is long-running: one run at a time, in the server. Closing the tab is safe; drafts and questions wait. The browser tab's title carries progress and questions.
- Often several releases at once: batches, season packs, drafts waiting for review.
- Used beside tracker sites, TMDB, TVDB and AniList, image hosts, torrent clients such as qBittorrent, Radarr, Sonarr and Scryer, and MediaInfo output.

## Capabilities and Constraints

- Movies and series: standard, daily and anime episodes, and packs. Some tracker-specific series paths are limited.
- Existing stack: Svelte 5, Tailwind 4, shadcn-svelte/bits-ui and Vite in `web/`; FastAPI in `nfoforge/server/`. The built page is served by NfoForge itself, so it has to work on a local network.
- Credentials are write-only in the page: it says whether each is filled in and never shows it.
- Settings and questions can come from plugins, so forms must take fields and content not known in advance.
- File names, release titles, paths and NFOs are long, exact strings. The user has to be able to check them in full.
- Terms are defined in `CONTEXT.md`. Use them as defined there; a group tag and a source group, for example, are different things.
- Public code, docs and examples never name private groups or their sites.

## Brand Commitments

- The name NfoForge and the hammer icon (`docs/images/hammer_merged.ico`, `web/public/favicon.png`).
- Light and dark mode, and an Appearance setting where the user picks the palette, accent color, size and corners. The setting stays; the palettes themselves are open to change.
- Voice: plain and literal. Say what happens, in short sentences. No hype, little jargon beyond the terms uploaders use.

## Evidence on Hand

- Docs in `docs/`, published at https://jesterr0.github.io/NfoForge/. Supported trackers and image hosts are listed in `docs/index.md`.
- Example MediaInfo and output in `docs/snippets/`.
- Browser tests in `web/tests/`, which show the page's real states.
- There are no testimonials, user counts, benchmarks or press. Do not make any up.

## Product Principles

1. **Nothing leaves without being seen.** What the page shows is what the tracker gets. Side effects come last, and the page says what they will be.
2. **Work it out, then ask.** Ask only what NfoForge cannot settle, in one place, with what it takes to answer right there.
3. **Show why.** A guessed value can be told apart from one the user set.
4. **Built for the hundredth upload.** Common work is quick, by keyboard and in bulk; what rarely changes stays out of the way but in reach.
5. **The user's rules win.** Names, templates, trackers and plugins are the user's to decide. Warn, and let them go on where it is safe.

## Accessibility & Inclusion

- Automated axe checks must report no violations, in light and dark and in every palette offered, changed or new ones included. The tests are in `web/tests/`.
- Everything works by keyboard, with focus that is visible and goes somewhere sensible.
- Reduced motion is respected.
- Pages work at 420 px wide with no sideways scrolling.
- No formal WCAG level has been chosen.
