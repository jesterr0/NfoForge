/** The paths in pasted text, one on each line, without the quotes of Windows' "Copy as path" or a file:// before them. */
export function pastedPaths(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => {
      const path = line
        .trim()
        .replace(/^(["'])(.*)\1$/, '$2')
        .trim()
      if (!/^file:\/\//i.test(path)) return path
      try {
        const local = decodeURIComponent(path.replace(/^file:\/\/(localhost)?/i, ''))
        return /^\/[a-z]:/i.test(local) ? local.slice(1).replaceAll('/', '\\') : local
      } catch {
        return path
      }
    })
    .filter(Boolean)
}
