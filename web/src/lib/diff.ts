/** A line in both texts, only in the first (`-`), or only in the second (`+`). */
export type DiffLine = { kind: ' ' | '-' | '+'; text: string }

/** Beyond this many differing lines a side, they are given as all gone and all new. */
const MOST = 2000

/** What to do to `before`, line by line, to have `after`. */
export function diffLines(before: string, after: string): DiffLine[] {
  const [a, b] = [before.split('\n'), after.split('\n')]
  let start = 0
  while (start < a.length && start < b.length && a[start] === b[start]) start++
  let end = 0
  while (end < a.length - start && end < b.length - start && a[a.length - 1 - end] === b[b.length - 1 - end]) end++

  const same = (lines: string[]) => lines.map((text): DiffLine => ({ kind: ' ', text }))
  const [gone, came] = [a.slice(start, a.length - end), b.slice(start, b.length - end)]
  return [...same(a.slice(0, start)), ...middle(gone, came), ...same(a.slice(a.length - end))]
}

function middle(a: string[], b: string[]): DiffLine[] {
  if (a.length > MOST || b.length > MOST)
    return [...a.map((text): DiffLine => ({ kind: '-', text })), ...b.map((text): DiffLine => ({ kind: '+', text }))]
  // the longest run of lines in common, from each place in both to their ends
  const width = b.length + 1
  const common = new Uint16Array((a.length + 1) * width)
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      common[i * width + j] =
        a[i] === b[j]
          ? common[(i + 1) * width + j + 1] + 1
          : Math.max(common[(i + 1) * width + j], common[i * width + j + 1])
  const lines: DiffLine[] = []
  let [i, j] = [0, 0]
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      lines.push({ kind: ' ', text: a[i++] })
      j++
    } else if (j >= b.length || (i < a.length && common[(i + 1) * width + j] >= common[i * width + j + 1]))
      lines.push({ kind: '-', text: a[i++] })
    else lines.push({ kind: '+', text: b[j++] })
  }
  return lines
}

/** The lines that differ with `around` more on each side; null where some are left out. */
export function folded(lines: DiffLine[], around = 3): (DiffLine | null)[] {
  const near = new Uint8Array(lines.length)
  lines.forEach((line, at) => {
    if (line.kind !== ' ') near.fill(1, Math.max(0, at - around), at + around + 1)
  })
  return lines.flatMap((line, at) => (near[at] ? [line] : at === 0 || near[at - 1] ? [null] : []))
}
