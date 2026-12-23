---
name: NfoForge
description: A dense, calm page for checking a release before it goes out.
colors:
  background: "#f1efed"
  foreground: "#1c1917"
  card: "#ffffff"
  primary: "#a84c08"
  primary-foreground: "#ffffff"
  muted: "#ebe9e6"
  muted-foreground: "#5f5f66"
  border: "#d9d6d3"
  input: "#d6d3d1"
  success: "#166534"
  warning: "#664c00"
  destructive: "#a81818"
  info: "#1d4ed8"
  background-dark: "#121214"
  foreground-dark: "#e7e5e4"
  card-dark: "#1c1c20"
  popover-dark: "#1a1a1d"
  primary-dark: "#f59e0b"
  primary-foreground-dark: "#1c1917"
  secondary-dark: "#232327"
  muted-dark: "#29292e"
  muted-foreground-dark: "#a1a1aa"
  border-dark: "#34343a"
  input-dark: "#3a3a40"
  success-dark: "#4ade80"
  warning-dark: "#fbbf24"
  destructive-dark: "#f87171"
  info-dark: "#60a5fa"
typography:
  headline:
    fontFamily: "'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.4
  title:
    fontFamily: "'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.5
  body:
    fontFamily: "'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.4286
  caption:
    fontFamily: "'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.3333
  exact:
    fontFamily: "'Cascadia Mono', Consolas, ui-monospace, monospace"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.4286
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  xl: "12px"
  full: "9999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "20px"
  "6": "24px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.label}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "32px"
  button-primary-hover:
    backgroundColor: "#8d3f05"
  button-primary-disabled:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.muted-foreground}"
  button-outline:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    typography: "{typography.label}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "32px"
  button-outline-hover:
    backgroundColor: "{colors.muted}"
  button-ghost:
    textColor: "{colors.foreground}"
    typography: "{typography.label}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "32px"
  button-ghost-hover:
    backgroundColor: "{colors.muted}"
  button-destructive:
    textColor: "{colors.destructive}"
    typography: "{typography.label}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "32px"
  input:
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "4px 10px"
    height: "32px"
  select:
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "6px 8px"
  panel:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.lg}"
  well:
    backgroundColor: "{colors.background}"
    rounded: "{rounded.md}"
    padding: "12px"
  badge:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.full}"
    padding: "2px 8px"
    height: "20px"
  nav-item:
    textColor: "{colors.muted-foreground}"
    typography: "{typography.label}"
    rounded: "{rounded.lg}"
    padding: "0 12px"
    height: "32px"
  tooltip:
    backgroundColor: "{colors.foreground}"
    textColor: "{colors.background}"
    typography: "{typography.caption}"
    rounded: "{rounded.md}"
    padding: "6px 12px"
---

# Design System: NfoForge

## Overview

**Creative North Star: "The Inspection Bench"**

NfoForge's page is a bench where finished work is laid out and checked before it ships. The light is even, the surface is quiet, and every part lies where it was last time. What matters is the piece on the bench: the name, the title, the NFO and the screenshots, shown exactly as each tracker will get them.

The page is dense because its users know what they are looking at. Text is small and even, panels are divided by hairlines instead of being spread apart, and what rarely changes is folded to one line that still says what it holds. Color is rare, so that when something is lit it means something: the next action, the current place, or a value that needs a look.

It is not a marketing-style dashboard: no large stat tiles, gradients, glass effects, oversized type or empty space around little information. It is not a playful consumer app either: no mascots, confetti, bouncy motion or oversized rounded shapes.

**Key Characteristics:**

- Warm gray ground, white or near-black panels, one orange accent.
- 14px interface text with weight, not size, doing most of the ranking.
- Exact strings in monospace, wrapped in full where they are checked.
- Flat: hairline borders and two alternating surfaces show what is inside what.
- Quiet motion that only says something is going on.
- Themeable: every color, size and corner goes through a token, since the user can change all of them.

## Colors

Warm neutrals with one hot accent, in a light and a dark theme of equal standing. The values here are those of Forge, the default palette. The tokens and the other seven palettes are in `web/src/app.css`.

### Primary

- **Forge Orange** (`#a84c08` light, `#f59e0b` dark): the fill of the main action, the icon and 15% tint of the current menu item, selected choices, focus rings, progress, links, and the mark on a value changed by the user. Text on it is white in light and near-black (`#1c1917`) in dark.

### Neutral

- **Bench Gray** (`#f1efed` light, `#121214` dark): the page itself, and wells inside a panel.
- **Panel** (`#ffffff` light, `#1c1c20` dark): panels, the side menu, dialogs and, in light, the pinned bar.
- **Raised** (Panel in light; in dark, Panel with 8% Ink mixed in): the pinned bar, which content scrolls under.
- **Ink** (`#1c1917` light, `#e7e5e4` dark): text, and the ground of tooltips.
- **Quiet Ink** (`#5f5f66` light, `#a1a1aa` dark): secondary text, summaries, labels in a list of facts, menu items not chosen.
- **Muted** (`#ebe9e6` light, `#29292e` dark): hover grounds, neutral badges, the track of a progress bar. At 50% it is the ground of a header strip.
- **Hairline** (`#d9d6d3` light, `#34343a` dark): borders and dividers. Fields use a slightly stronger one (`#d6d3d1` light, `#3a3a40` dark).

### Status

- **Done Green** (`#166534` light, `#4ade80` dark): ready, finished, connected.
- **Look Amber** (`#664c00` light, `#fbbf24` dark): needs a look or an answer.
- **Stop Red** (`#a81818` light, `#f87171` dark): failed, invalid, or an action that deletes.
- **Running Blue** (`#1d4ed8` light, `#60a5fa` dark): under way or queued.

A status is a word in its color, a badge with a 15% tint of it, or a box with a 40 to 60% border of it and at most a 5% tint.

### Named Rules

**The One Lit Action Rule.** One filled orange button in each bar, panel or dialog: the action that moves the release on. Everything beside it is outline or ghost.

**The Fixed Meaning Rule.** Green, amber, red and blue mean the same in every palette. A palette changes the neutrals and the accent, never a status color.

**The Word Beside It Rule.** A status is never color alone; it always has a word or an icon with a name. Look Amber leans to yellow in the light theme to stay apart from the orange of Forge and Ember; keep it there when an accent changes.

## Typography

**Display / Body Font:** Segoe UI Variable (with Segoe UI, system-ui, sans-serif)
**Label-Mono Font:** Cascadia Mono (with Consolas, ui-monospace, monospace)

**Character:** The system's own interface face, plain and familiar, with a monospace for anything that has to be exact. No fonts are downloaded.

### Hierarchy

- **Headline** (600, 1.25rem, 1.4): the page's name, once at the top of each page.
- **Title** (600, 1rem, 1.5): a release's name in the pinned bar and the title of a section. A settings panel's title is Body size at 500.
- **Body** (400, 0.875rem, 1.5): everything else by default.
- **Label** (500, 0.875rem, 20px line): buttons, field labels, fold titles, tracker names.
- **Caption** (400, or 500 for a status, 0.75rem, 16px line): notes under a field, badges, "set by you", versions, counts.
- **Exact** (monospace, 400, 0.875rem, 20px line): file names, paths, tracker titles, tokens. NFO text is the same face at 0.75rem.

Numbers that change or line up (counts, percentages, sizes) use tabular figures.

### Named Rules

**The Exact String Rule.** What a tracker or the disk will get is set in monospace, and wraps instead of being cut off wherever the user checks it. Only a one-line summary or a menu entry may be truncated.

**The Weight Before Size Rule.** Rank with 500 or 600 weight and Quiet Ink before reaching for a larger size. Three sizes carry nearly the whole page: 0.75, 0.875 and 1rem.

## Layout

A fixed side menu (14rem, or 3.5rem as icons) beside one scrolling column. The column fills the window up to 100rem, with 16px of padding, 24px from 640px on. The menu collapses to icons by itself below 1024px, or by choice above it.

- **Rhythm:** 4, 8, 12, 16, 20 and 24px. 8px between controls, 16px inside a panel, 12px between the panels of a release, 20px between the blocks of a page.
- **Rows:** 32px controls; fold and list rows of about 40px (8 to 10px above and below, 16px at the sides), divided by hairlines.
- **Release page:** a bar pinned to the top from 640px on, holding the name, the status, the way to each section and the main action. Under it, one box for what is going on or asked, then Release, Presentation and Trackers.
- **Settings:** a 12rem section list beside the form from 768px on; below that, the list is a select.
- **Breakpoints:** 640, 768, 1024 and 1280px. Parts that live in panels of different widths use container queries instead (576 and 672px).
- **Narrow windows:** rows wrap, and wide tables scroll in their own box. The page itself does not scroll sideways at 420px.

### Named Rules

**The Rem Rule.** Sizes and gaps are in rem. The Size setting scales the root to 90, 100 or 110%, and anything in fixed pixels falls out of step.

**The Folded Line Rule.** A folded part still says what it holds, and says "set by you" when the user changed it. It opens by itself only when something in it needs a look.

## Elevation & Depth

Flat. A 1px border and a change of surface show what is inside what; panels cast no shadow at rest. In a panel, a nested box takes the page's color, and a box in that one takes the panel's again. In dark, the first of these is halfway between the two, so it does not look like a hole.

### Shadow Vocabulary

- **Pinned** (`box-shadow: 0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)`): the release's bar, which content scrolls under. In dark a shadow is hardly seen, so the bar is lighter than the panels as well and its shadow is deeper (`0 6px 16px -2px rgb(0 0 0 / 0.55)`). Use the `raised` class, which also lifts the hairlines, fields and hover grounds on it.
- **Floating** (`box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)`): hints, popovers, a row being dragged.
- **Over the page** (`box-shadow: 0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)`): dialogs, and the bar for unsaved settings.

### Named Rules

**The Shadow Means Floating Rule.** A shadow says that something lies above the page and that content can pass under it. Anything that scrolls along with the page has a border instead.

**The Alternating Well Rule.** Nested boxes alternate between the two surfaces. Use the `well` class; do not add a third gray. Raised is not one of them: it is only for a bar that is pinned over the page.

## Shapes

Gently rounded and consistent: 8px for panels, buttons and text fields, 6px for wells, selects, notices and menu entries, 4px for keycaps and focus outlines on text. Badges and progress bars are fully round. All but those follow the Corners setting (3.2, 8, 12.8 or 17.6px as the base, with the others 4px and 2px smaller and 4px larger).

Lines are 1px. The box that asks something is the exception, with a 2px border of 60% Forge Orange. An empty list has a dashed border. An unsaved setting has a 2px orange line along its left edge, drawn inside so nothing moves.

Icons are Lucide outlines, 16px in the page, 18px in the menu, and take the color of their text.

## Components

### Buttons

Compact and plain; the fill says how much a button matters.

- **Shape:** 8px corners, 32px high (24, 28 and 36px sizes exist; the pinned bar uses 36px), 10px at the sides, Label text, icon before the word with a 6px gap.
- **Primary:** Forge Orange with its own text color. Hover mixes in 12% black. Its label says what will happen and to how many: "Upload to 3 trackers".
- **Outline:** a hairline border on the page's color (a faint field tint in dark). Hover is Muted. The usual choice beside a primary.
- **Ghost:** no ground until hover. Icon buttons, menu entries and small row actions.
- **Destructive:** Stop Red text on a 10% tint of it (20% in dark), 20% on hover (30% in dark). Never a solid red fill.
- **Focus:** the border takes the ring color, with a 3px ring of 50% of it. **Active:** moves down 1px. **Disabled:** a primary turns Muted with Quiet Ink; the others go to 50% opacity.

### Chips

- **State badge:** fully round, 20px high, Caption at 500, with a 15% tint of its status color and the text in that color. A draft is neutral.
- **Filter:** small (28px) ghost buttons in a row, with the count in Quiet Ink. The chosen one has the neutral fill.

### Cards / Containers

- **Panel:** Panel color, hairline border, 8px corners, no shadow. Its parts are divided by hairlines and padded 16px. A release section has its title in a row of its own above a hairline; a settings panel's title row also has a 50% Muted ground and may hold a note and small actions.
- **Card:** the shadcn card on Upload, Presets, the login settings, the profile check, runs and finished releases. It differs from the panel: 12px corners and a 1px ring of 10% Ink instead of a border.
- **Well:** a nested box for a list, table or small form in a panel: 6px corners, hairline border, 8 to 12px of padding, and its own scrolling when long.
- **Notice:** 6px corners, a 40 to 60% border of its status color and 12px of padding. It says what is wrong and holds the button that settles it.

### Inputs / Fields

- **Style:** no fill in light, a 30% field tint in dark, with a 1px border in the field color. Text fields are 32px with 8px corners; selects and text boxes have 6px. Text boxes grow with their text up to a limit.
- **Label:** above the field, with help in Caption below it.
- **Checkboxes and radios:** the browser's own, 16px, in Forge Orange.
- **Choice cards:** a bordered label; the chosen one has an orange border and a 10% orange tint.
- **Focus:** as buttons. **Error:** a red border and ring, and the reason in a bubble at the field. **Disabled:** 50% opacity.

### Navigation

- **Side menu:** Panel color with a hairline at its right. Entries are 32px high with an 18px icon, in Quiet Ink. The current one has a 15% orange tint, Ink text at 600 and an orange icon. An orange dot marks unsaved settings. Its foot shows the run going on and the connection.
- **Collapsed:** icons only, each with a tooltip to its right.
- **Tabs:** text on a hairline, with a 2px orange line under the open one. They scroll sideways when they do not fit.

### Pinned Release Bar

The release's name, its status as a colored sentence ("Ready to upload.", "1 question needs you.") with what Upload does, a link to each section with an amber count of what there is to check in it, and the actions, with one primary at the right. Rare ones and deleting are in the More menu, by name. What goes out, in Exact text, is under the bar and scrolls away, so the bar stays under about 130px. Its height is the scroller's scroll padding: nothing the keyboard reaches ends up under it. Below 640px it is not pinned; Approve and Upload are in a bar at the bottom. When something is made again, a 2px orange line runs along its bottom edge, so nothing moves.

### Now Box

The one place that says what is being worked out and asks what only the user knows. It has a 2px orange border while it asks, holds everything needed to answer, and goes away once the release is ready.

### Fold

A full-width row: a chevron, a title in Label weight, a one-line summary in Quiet Ink, and "set by you" or an amber warning at the end. The chevron turns 90 degrees. The browser's own find still finds what is folded away.

### Tracker Row

A tracker's tick and name, its title in Exact text, and a well with its NFO and options. The well's first line is a fold of its own, with the template and the screenshots as its summary. Rows are folded, so every tracker is seen at once; a lone one is open. While one is read, its name stays under the pinned bar. Trackers to add are outline buttons in equal columns, with "not set up" in Quiet Ink at their end.

### Progress

An 8px track in Muted with an orange fill, the message above it and the count or percentage at the right. When the share is not known, a bar travels across it instead of standing still.

### Log

A well of a fixed height, always open, so nothing moves as it grows. Its first row has its name and small ghost actions. Lines are 12px monospace with the time in Quiet Ink before them; a stage is a title in the page's own font, and a warning, an error or a success has its icon and color. A traceback is its last line, with the rest folded. It follows its end until it is scrolled.

### Motion

Colors, borders and chevrons change over 150ms (`cubic-bezier(0.4, 0, 0.2, 1)`), tooltips and menus appear in about 100 to 150ms, and nothing bounces. What is being made again dims to 60% only after 400ms, so quick changes do not flicker. With reduced motion, transitions are cut to nothing, spinners turn slowly and the travelling bar stands still.

## Do's and Don'ts

### Do:

- **Do** take every color from a token, so all eight palettes, both themes, pure black and the user's own accent keep working.
- **Do** keep text at 4.5:1 or better in light and dark. Forge Orange on Muted is the tightest pair in the light theme, at 4.7:1.
- **Do** set names, paths, titles and NFOs in monospace and let them wrap in full where they are checked.
- **Do** keep one filled orange button in each bar, panel or dialog, and let its label say what will happen.
- **Do** put a word or a named icon beside every status color.
- **Do** use sizes and gaps in rem, from the 4, 8, 12, 16, 20 and 24px steps.
- **Do** overlay progress and change marks, so the page does not move under the user.
- **Do** put a problem's fix in the notice that names the problem.

### Don't:

- **Don't** build a marketing-style dashboard: no large stat tiles, gradients, glass effects, oversized type or empty space around little information.
- **Don't** make it a playful consumer app: no mascots, confetti, bouncy motion or oversized rounded shapes.
- **Don't** put a shadow on something that scrolls along with the page.
- **Don't** change what green, amber, red and blue mean, or use them as decoration.
- **Don't** fill a button with solid red; deleting is red text on a tint.
- **Don't** cut off a name, path or title where the user has to check it.
- **Don't** load fonts, icons or styles from outside. The page comes from the user's own server and has to look right without the internet; only a release's poster comes from elsewhere.
- **Don't** rely on hover alone; what a hint says has to be reachable by keyboard and touch where it matters.
