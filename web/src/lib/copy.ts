/** Copies `text` and says how that went. `shown` is the element with the same text: it is selected instead where there is
 * no clipboard, which is over plain HTTP from another device. */
export async function copyText(text: string, shown?: HTMLElement): Promise<string> {
  try {
    await navigator.clipboard.writeText(text)
    return 'Copied'
  } catch {
    if (!shown) return 'It could not be copied'
    getSelection()?.selectAllChildren(shown)
    return 'Selected, press Ctrl+C'
  }
}
