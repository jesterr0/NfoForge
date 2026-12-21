"""Choosing screenshots without the desktop viewer.

A headless run that is asked to let a person choose writes `review.html`
beside the generated images: every candidate, numbered, with the automatic
selection already ticked. It is a plain file with relative links, so it can be
opened where the run happened or copied elsewhere along with the images. The
page builds the answer (the numbers picked, or "auto"), which is given back to
the run like any other answer.
"""

from __future__ import annotations

from collections.abc import Sequence
import html
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote

REVIEW_PAGE_NAME = "review.html"
AUTO = "auto"
"""The answer that keeps the automatic selection."""

_RANGE = re.compile(r"^(\d+)\s*-\s*(\d+)$")


def parse_picks(value: Any, total: int) -> list[int] | None:
    """The 0-based groups an answer picks, or None for the automatic selection.

    Takes what a person would type, 1-based: "auto", "3", "1,4,7", "1 4 7",
    "2-5", or a JSON list of numbers. Raises ValueError, saying why, for an
    answer that picks nothing or a number that is not on offer.
    """
    if value is None or value is True:
        return None
    if isinstance(value, bool):
        raise ValueError("Pick the screenshots by number, or answer auto")
    if isinstance(value, int):
        numbers = [value]
    elif isinstance(value, list | tuple):
        numbers = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int | str):
                raise ValueError(f"Not a screenshot number: {item!r}")
            numbers.extend(_numbers(str(item)))
    else:
        text = str(value).strip()
        if not text or text.lower() == AUTO:
            return None
        numbers = _numbers(text)

    if not numbers:
        raise ValueError("No screenshots were picked")
    outside = sorted({number for number in numbers if not 1 <= number <= total})
    if outside:
        raise ValueError(
            f"There is no screenshot {', '.join(map(str, outside))} "
            f"(they are numbered 1 to {total})"
        )
    return sorted({number - 1 for number in numbers})


def _numbers(text: str) -> list[int]:
    numbers: list[int] = []
    for part in re.split(r"[,\s]+", text.strip()):
        if not part:
            continue
        span = _RANGE.match(part)
        if span:
            start, end = int(span.group(1)), int(span.group(2))
            if start > end:
                start, end = end, start
            numbers.extend(range(start, end + 1))
        elif part.isdecimal():
            numbers.append(int(part))
        else:
            raise ValueError(f"Not a screenshot number: {part!r}")
    return numbers


def pick_problem(
    picked: int, *, comparison: bool, minimum: int, maximum: int
) -> str | None:
    """Why `picked` groups break the profile's limits, if they do.

    The limits count images (0 means none), two per comparison pair.
    """
    size = 2 if comparison else 1
    images = picked * size
    unit = "comparison pairs" if comparison else "screenshots"
    if minimum and images < minimum:
        return (
            f"{picked} {unit} picked; this profile needs at least {-(-minimum // size)}"
        )
    if maximum and images > maximum:
        return f"{picked} {unit} picked; this profile allows at most {maximum // size}"
    return None


def answer_for(picks: Sequence[int], automatic: Sequence[int]) -> str:
    """The answer that gives `picks` (0-based): "auto" when it is the automatic set."""
    if sorted(picks) == sorted(automatic):
        return AUTO
    return ",".join(str(index + 1) for index in sorted(picks))


def _link(path: Path, base: Path) -> str:
    try:
        relative = path.relative_to(base).as_posix()
    except ValueError:
        return path.resolve().as_uri()
    return quote(relative)


def write_review_page(
    output_directory: Path,
    groups: Sequence[Sequence[Path]],
    *,
    comparison: bool,
    automatic: Sequence[int],
    minimum: int,
    maximum: int,
    title: str,
    sync_images: Sequence[Path] = (),
    labels: tuple[str, str] = ("Source", "Encode"),
) -> Path:
    """Write the review page for `groups` and return its path.

    `automatic` are the 0-based groups the automatic selection takes; they
    start ticked. `sync_images` are FrameForge's sync check images, shown
    first when it could not confirm the sync.
    """
    data = {
        "comparison": comparison,
        "automatic": list(automatic),
        "minimum": minimum,
        "maximum": maximum,
        "labels": list(labels),
        "groups": [
            [
                {"src": _link(image, output_directory), "name": image.name}
                for image in group
            ]
            for group in groups
        ],
    }
    sync = "".join(
        f'<li><a href="{html.escape(_link(image, output_directory))}">'
        f'<img src="{html.escape(_link(image, output_directory))}" alt="" '
        f'loading="lazy"></a><span>{html.escape(image.name)}</span></li>'
        for image in sync_images
    )
    sync_section = (
        '<details class="sync" open><summary>FrameForge could not confirm that '
        "the source and encode are in sync</summary><p>Check these frames before "
        "picking. If they do not line up, answer the sync question no.</p>"
        f'<ul class="sync-grid">{sync}</ul></details>'
        if sync_images
        else ""
    )
    payload = json.dumps(data).replace("</", "<\\/")
    page = (
        _PAGE.replace("{{title}}", html.escape(title))
        .replace("{{sync}}", sync_section)
        .replace("{{data}}", payload)
    )
    path = output_directory / REVIEW_PAGE_NAME
    path.write_text(page, encoding="utf-8")
    return path


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Screenshots: {{title}}</title>
<style>
:root {
  color-scheme: light dark;
  --bg: #f6f6f4; --panel: #ffffff; --text: #1d1d1b; --muted: #5f5f5a;
  --line: #d8d8d2; --accent: #1f6feb; --picked: #1a7f37; --warn: #9a6700;
  @media (prefers-color-scheme: dark) {
    --bg: #121212; --panel: #1c1c1c; --text: #ececea; --muted: #a3a39d;
    --line: #333331; --accent: #58a6ff; --picked: #3fb950; --warn: #d29922;
  }
  accent-color: var(--picked);
}
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.5 system-ui, sans-serif; background: var(--bg); color: var(--text); }
header { padding: 1rem 1.25rem .5rem; }
h1 { font-size: 1.25rem; margin: 0 0 .25rem; overflow-wrap: anywhere; }
header p { margin: 0; color: var(--muted); }
kbd { font: 12px ui-monospace, monospace; border: 1px solid var(--line); border-radius: 4px; padding: 0 .3em; }
.bar {
  position: sticky; top: 0; z-index: 1; display: flex; flex-wrap: wrap; gap: .5rem 1rem;
  align-items: center; padding: .6rem 1.25rem; background: var(--panel);
  border-block: 1px solid var(--line);
}
.bar .count[data-bad] { color: var(--warn); font-weight: 600; }
.answer { display: inline-flex; align-items: center; gap: .4rem; }
.answer code {
  font: 14px ui-monospace, monospace; padding: .15rem .45rem; border: 1px solid var(--line);
  border-radius: 6px; background: var(--bg); overflow-wrap: anywhere;
}
button {
  font: inherit; min-inline-size: 24px; min-block-size: 24px; padding: .25rem .7rem;
  border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--text); cursor: pointer;
}
button:hover { border-color: var(--accent); }
.copy { position: relative; }
.tip { position: absolute; inset-block-start: 100%; inset-inline-start: 0; font-size: 12px; color: var(--picked); white-space: nowrap; opacity: 0; transition: opacity .15s; }
.tip:not(:empty) { opacity: 1; }
main { padding: 1rem 1.25rem 3rem; }
.grid { list-style: none; margin: 0; padding: 0; display: grid; gap: 1rem; grid-template-columns: repeat(auto-fill, minmax(min(100%, max(36rem, calc((100% - 2rem) / 3))), 1fr)); }
.card { background: var(--panel); border: 2px solid var(--line); border-radius: 8px; padding: .5rem; }
.card:has(input:checked) { border-color: var(--picked); }
.card .head { display: flex; justify-content: space-between; align-items: center; gap: .5rem; padding: 0 .1rem .4rem; }
.card label { display: inline-flex; gap: .4rem; align-items: center; cursor: pointer; font-weight: 600; }
.card .auto { font-size: 12px; color: var(--muted); }
.shots { display: grid; gap: .35rem; grid-auto-flow: column; grid-auto-columns: 1fr; }
.shots button { padding: 0; border: 0; background: none; display: block; position: relative; }
.shots img { display: block; inline-size: 100%; block-size: auto; border-radius: 4px; }
.shots .tag { position: absolute; inset-block-end: .3rem; inset-inline-start: .3rem; font-size: 11px; padding: 0 .35rem; border-radius: 3px; background: #000a; color: #fff; }
.sync { margin: 0 0 1.25rem; padding: .75rem 1rem; border: 2px solid var(--warn); border-radius: 8px; background: var(--panel); }
.sync summary { font-weight: 600; color: var(--warn); cursor: pointer; }
.sync-grid { list-style: none; padding: 0; margin: .5rem 0 0; display: grid; gap: .5rem; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); }
.sync-grid img { inline-size: 100%; display: block; }
.sync-grid span { font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
dialog { padding: 0; border: 0; max-inline-size: 100vw; max-block-size: 100vh; inline-size: 100vw; block-size: 100vh; background: #000; color: #eee; }
dialog:modal { overscroll-behavior: contain; }
dialog::backdrop { background: #000d; overflow: hidden; overscroll-behavior: contain; }
dialog[open] { display: grid; grid-template-rows: auto 1fr; }
.view-bar { display: flex; flex-wrap: wrap; gap: .5rem 1rem; align-items: center; padding: .5rem 1rem; background: #111; }
.view-bar h1 { font-size: 1rem; margin: 0; }
.view-bar button { background: #222; color: #eee; border-color: #444; }
.view-bar label { display: inline-flex; gap: .4rem; align-items: center; }
.stage { overflow: auto; display: grid; place-items: center; }
.stage img { max-inline-size: 100%; max-block-size: 100%; object-fit: contain; cursor: zoom-in; }
.stage[data-actual] { place-items: start; }
.stage[data-actual] img { max-inline-size: none; max-block-size: none; cursor: zoom-out; }
</style>
</head>
<body>
<header>
  <h1>{{title}}</h1>
  <p>Tick the screenshots to use; the automatic selection starts ticked. Click a
  screenshot to view it full size: <kbd>&larr;</kbd> <kbd>&rarr;</kbd> move,
  <kbd>Space</kbd> flips source and encode, <kbd>P</kbd> picks it, <kbd>Esc</kbd> closes.
  Then give the answer below to the waiting job:
  <code>nfoforge jobs answer JOB ANSWER</code> (<code>nfoforge jobs list --waiting</code>
  shows the job), or type it at the prompt if the run is asking.</p>
</header>
<div class="bar">
  <span class="count" id="count" aria-live="polite"></span>
  <span class="answer">Answer: <code id="answer"></code>
    <span class="copy">
      <button type="button" id="copy" aria-label="Copy the answer">Copy</button>
      <span class="tip" role="status"></span>
    </span>
  </span>
  <button type="button" id="reset">Back to automatic</button>
  <button type="button" id="none">Clear</button>
</div>
<main>
  {{sync}}
  <ol class="grid" id="grid"></ol>
</main>
<dialog id="viewer" aria-labelledby="viewer-title" closedby="any">
  <div class="view-bar">
    <h1 id="viewer-title"></h1>
    <label><input type="checkbox" id="viewer-pick"> Use it</label>
    <button type="button" id="prev" aria-label="Previous screenshot">&larr;</button>
    <button type="button" id="next" aria-label="Next screenshot">&rarr;</button>
    <button type="button" id="flip" hidden>Flip</button>
    <form method="dialog"><button>Close</button></form>
  </div>
  <div class="stage" id="stage"><img id="viewer-img" alt=""></div>
</dialog>
<script type="application/json" id="data">{{data}}</script>
<script>
const data = JSON.parse(document.getElementById('data').textContent);
const automatic = new Set(data.automatic);
const picked = new Set(data.automatic);
const grid = document.getElementById('grid');
const size = data.comparison ? 2 : 1;
const unit = data.comparison ? 'comparison pairs' : 'screenshots';
const boxes = [];

data.groups.forEach((group, index) => {
  const item = document.createElement('li');
  item.className = 'card';
  const head = document.createElement('div');
  head.className = 'head';
  const label = document.createElement('label');
  const box = document.createElement('input');
  box.type = 'checkbox';
  box.checked = picked.has(index);
  box.addEventListener('change', () => { setPicked(index, box.checked); });
  label.append(box, ` ${index + 1}`);
  head.append(label);
  if (automatic.has(index)) {
    const tag = document.createElement('span');
    tag.className = 'auto';
    tag.textContent = 'automatic pick';
    head.append(tag);
  }
  const shots = document.createElement('div');
  shots.className = 'shots';
  group.forEach((image, side) => {
    const open = document.createElement('button');
    open.type = 'button';
    open.setAttribute('aria-label', `View ${index + 1} full size`);
    const img = document.createElement('img');
    img.src = image.src;
    img.alt = image.name;
    img.loading = 'lazy';
    open.append(img);
    if (data.comparison) {
      const tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = data.labels[side] ?? image.name;
      open.append(tag);
    }
    open.addEventListener('click', () => show(index, side));
    shots.append(open);
  });
  item.append(head, shots);
  grid.append(item);
  boxes.push(box);
});

function answer() {
  const chosen = [...picked].sort((a, b) => a - b);
  const auto = [...automatic].sort((a, b) => a - b);
  if (chosen.length === auto.length && chosen.every((value, i) => value === auto[i])) return 'auto';
  return chosen.map((value) => value + 1).join(',');
}

function update() {
  const images = picked.size * size;
  const count = document.getElementById('count');
  let problem = '';
  if (picked.size === 0) problem = 'nothing picked';
  else if (data.minimum && images < data.minimum) problem = `needs at least ${Math.ceil(data.minimum / size)}`;
  else if (data.maximum && images > data.maximum) problem = `at most ${Math.floor(data.maximum / size)} allowed`;
  count.textContent = `${picked.size} ${unit} picked` + (problem ? ` (${problem})` : '');
  count.toggleAttribute('data-bad', Boolean(problem));
  document.getElementById('answer').textContent = answer();
}

function setPicked(index, on) {
  if (on) picked.add(index); else picked.delete(index);
  boxes[index].checked = on;
  if (viewer.open && current === index) viewerPick.checked = on;
  update();
}

document.getElementById('reset').addEventListener('click', () => {
  boxes.forEach((box, index) => setPicked(index, automatic.has(index)));
});
document.getElementById('none').addEventListener('click', () => {
  boxes.forEach((box, index) => setPicked(index, false));
});

const tip = document.querySelector('.tip');
let tipTimer;
function legacyCopy(text) {
  const previousFocus = document.activeElement;
  const field = Object.assign(document.createElement('textarea'), { value: text });
  field.setAttribute('readonly', '');
  field.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
  document.body.append(field);
  field.select();
  try {
    return document.execCommand('copy');
  } finally {
    field.remove();
    previousFocus?.focus({ preventScroll: true });
  }
}
document.getElementById('copy').addEventListener('click', async () => {
  const text = answer();
  let ok = true;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    ok = legacyCopy(text);
  }
  clearTimeout(tipTimer);
  tip.textContent = '';
  requestAnimationFrame(() => { tip.textContent = ok ? 'Copied' : 'Copy failed'; });
  tipTimer = setTimeout(() => { tip.textContent = ''; }, 2000);
});

const viewer = document.getElementById('viewer');
const viewerImg = document.getElementById('viewer-img');
const viewerPick = document.getElementById('viewer-pick');
const stage = document.getElementById('stage');
const flip = document.getElementById('flip');
let current = 0;
let side = 0;

function render() {
  const group = data.groups[current];
  const image = group[side] ?? group[0];
  viewerImg.src = image.src;
  viewerImg.alt = image.name;
  const which = data.comparison ? ` - ${data.labels[side] ?? ''}` : '';
  document.getElementById('viewer-title').textContent =
    `${current + 1} of ${data.groups.length}${which}`;
  viewerPick.checked = picked.has(current);
  flip.hidden = group.length < 2;
}

function show(index, startSide = 0) {
  current = index;
  side = startSide;
  render();
  if (!viewer.open) viewer.showModal();
}

function move(step) {
  current = (current + step + data.groups.length) % data.groups.length;
  render();
}

document.getElementById('prev').addEventListener('click', () => move(-1));
document.getElementById('next').addEventListener('click', () => move(1));
flip.addEventListener('click', () => { side = 1 - side; render(); });
viewerPick.addEventListener('change', () => setPicked(current, viewerPick.checked));
viewerImg.addEventListener('click', () => stage.toggleAttribute('data-actual'));
viewer.addEventListener('keydown', (event) => {
  if (event.target instanceof HTMLButtonElement && (event.key === ' ' || event.key === 'Enter')) return;
  if (event.key === 'ArrowRight') { move(1); event.preventDefault(); }
  else if (event.key === 'ArrowLeft') { move(-1); event.preventDefault(); }
  else if (event.key === ' ' && data.groups[current].length > 1) { side = 1 - side; render(); event.preventDefault(); }
  else if (event.key === 'p' || event.key === 'P') { setPicked(current, !picked.has(current)); }
});

update();
</script>
</body>
</html>
"""
