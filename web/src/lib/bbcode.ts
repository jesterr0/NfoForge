// Reads the BBCode of an NFO into a tree, for a page to draw as elements (never as HTML). What is not known or not closed
// stays as the text it is, so nothing of an NFO is ever hidden.

export type Markup = string | { tag: string; arg: string; children: Markup[] }

/** The tags that are drawn. `raw` ones hold text or an address, and no other tags. */
const TAGS: Record<string, 'nested' | 'raw'> = {
  b: 'nested',
  i: 'nested',
  u: 'nested',
  s: 'nested',
  center: 'nested',
  left: 'nested',
  right: 'nested',
  align: 'nested',
  color: 'nested',
  size: 'nested',
  font: 'nested',
  url: 'nested',
  quote: 'nested',
  spoiler: 'nested',
  hide: 'nested',
  note: 'nested',
  alert: 'nested',
  h1: 'nested',
  h2: 'nested',
  h3: 'nested',
  list: 'nested',
  '*': 'nested',
  table: 'nested',
  tr: 'nested',
  th: 'nested',
  td: 'nested',
  img: 'raw',
  code: 'raw',
  pre: 'raw',
  mediainfo: 'raw',
  comparison: 'raw',
}

/** An NFO nests a few deep. One that goes on is drawn as text from here, instead of filling the stack. */
const DEEPEST = 40

type Open = { tag: string; arg: string; written: string; children: Markup[] }

export function readMarkup(text: string): Markup[] {
  const top: Markup[] = []
  const open: Open[] = []
  const into = () => open.at(-1)?.children ?? top
  const say = (words: string) => {
    if (!words) return
    const list = into()
    if (typeof list.at(-1) === 'string') list[list.length - 1] += words
    else list.push(words)
  }
  const close = () => {
    const { tag, arg, children } = open.pop()!
    into().push({ tag, arg, children })
  }
  /** Left open: what it holds stands on its own, after the tag as it was written. */
  const give = () => {
    const { written, children } = open.pop()!
    say(written)
    for (const child of children) {
      if (typeof child === 'string') say(child)
      else into().push(child)
    }
  }
  /** An item of a list needs no closing tag. */
  const closeItem = () => {
    const item = open.findLastIndex(({ tag }) => tag === '*')
    if (item === -1 || open.findLastIndex(({ tag }) => tag === 'list') > item) return
    while (open.length > item + 1) give()
    close()
  }

  const tags = /\[(\/?)([a-z][a-z0-9]*|\*)((?:=|\s)[^\]\n]*)?\]/gi
  const unclosed = new Set<string>()
  let at = 0
  for (let found = tags.exec(text); found; found = tags.exec(text)) {
    const [written, slash, name, rest = ''] = found
    const tag = name.toLowerCase()
    if (!Object.hasOwn(TAGS, tag)) continue
    say(text.slice(at, found.index))
    at = tags.lastIndex
    const arg = rest
      .replace(/^\s*=?/, '')
      .trim()
      .replace(/^(["'])(.*)\1$/, '$2')
    if (slash) {
      if (tag === 'list') closeItem()
      const from = open.findLastIndex((one) => one.tag === tag)
      if (from === -1) {
        say(written)
        continue
      }
      while (open.length > from + 1) give()
      close()
    } else if (TAGS[tag] === 'raw') {
      const end = unclosed.has(tag) ? -1 : text.slice(at).search(new RegExp(`\\[/${tag}\\]`, 'i'))
      if (end === -1) {
        unclosed.add(tag) // nor will a later one be
        say(written)
        continue
      }
      into().push({ tag, arg, children: [text.slice(at, at + end)] })
      at += end + tag.length + 3
      tags.lastIndex = at
    } else if (open.length >= DEEPEST) say(written)
    else {
      if (tag === '*') closeItem()
      open.push({ tag, arg, written, children: [] })
    }
  }
  say(text.slice(at))
  closeItem()
  while (open.length) give()
  return top
}

export const hasMarkup = (tree: Markup[]): boolean => tree.some((item) => typeof item !== 'string')

/** An address a link or a picture may have: a web page's, and no script's. */
export function webAddress(text: string): string | null {
  const given = text.trim()
  if (!/^https?:\/\//i.test(given)) return null
  return URL.parse(given)?.href ?? null
}

export const textOf = (items: Markup[]): string =>
  items.map((item) => (typeof item === 'string' ? item : textOf(item.children))).join('')

/** A color as CSS takes it, and nothing else CSS would. */
export const colorOf = (arg: string): string | null =>
  /^(#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})|[a-z]{3,20})$/i.test(arg) ? arg : null

/** From 1 to 7 as forums count them, or in pixels. */
export function sizeOf(arg: string): string | null {
  const size = Number(/^(\d{1,3})(?:px)?$/i.exec(arg)?.[1] ?? 0)
  if (!size) return null
  return size <= 7 ? `${[10, 12, 13, 15, 18, 24, 32][size - 1]}px` : `${Math.min(size, 36)}px`
}
