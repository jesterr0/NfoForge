<script lang="ts">
  // A path on the server: typed or pasted, or picked from the server's folders (the release is there, not here).
  import FolderOpenIcon from '@lucide/svelte/icons/folder-open'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { pastedPaths } from '$lib/paste'
  import FileBrowser from './FileBrowser.svelte'

  let {
    id,
    label,
    value = $bindable(''),
    placeholder = '',
    required = false,
    pick = 'any',
    start = '',
    describedby,
    profile,
    onmore,
  }: {
    id: string
    /** Its name, when no <label> names it. */
    label?: string
    value?: string
    placeholder?: string
    required?: boolean
    /** What may be chosen: a file, a folder, or either (a release is a file, a folder or a disc). */
    pick?: 'any' | 'file' | 'folder'
    /** The folder to browse from while nothing is filled in. */
    start?: string
    /** The id of the text that explains it. */
    describedby?: string
    /** Whose releases are marked in the browser. */
    profile?: string
    /** Several may be picked or pasted at once: this one takes the first, and this is given the others. */
    onmore?: (paths: string[]) => void
  } = $props()

  let browsing = $state(false)

  /** A list of paths fills as many of these; the quotes around one are left out. */
  function onpaste(e: ClipboardEvent & { currentTarget: HTMLInputElement }) {
    const text = e.clipboardData?.getData('text/plain') ?? ''
    const paths = pastedPaths(text)
    const several = Boolean(onmore) && paths.length > 1
    if (!several && (paths.length !== 1 || paths[0] === text.trim())) return
    e.preventDefault()
    const { selectionStart, selectionEnd } = e.currentTarget
    const replaced = !value.trim() || (selectionStart === 0 && selectionEnd === value.length)
    if (!several || replaced) value = paths.shift()!
    if (paths.length) onmore?.(paths)
  }
</script>

<div class="flex gap-2">
  <Input
    {id}
    aria-label={label}
    class="font-mono"
    {placeholder}
    {required}
    aria-describedby={describedby}
    {onpaste}
    bind:value
  />
  <Button type="button" variant="outline" onclick={() => (browsing = true)}>
    <FolderOpenIcon /><span class="max-sm:sr-only">Browse</span>
  </Button>
</div>
{#if browsing}
  <FileBrowser
    start={value || start}
    {pick}
    many={Boolean(onmore)}
    {profile}
    onchoose={([first, ...others]) => {
      value = first
      if (others.length) onmore?.(others)
      browsing = false
    }}
    onclose={() => (browsing = false)}
  />
{/if}
