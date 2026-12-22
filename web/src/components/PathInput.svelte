<script lang="ts">
  // A path on the server: typed or pasted, or picked from the server's folders (the release is there, not here).
  import FolderOpenIcon from '@lucide/svelte/icons/folder-open'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import FileBrowser from './FileBrowser.svelte'

  let {
    id,
    value = $bindable(''),
    placeholder = '',
    required = false,
    pick = 'any',
    describedby,
  }: {
    id: string
    value?: string
    placeholder?: string
    required?: boolean
    /** What may be chosen: a file, a folder, or either (a release is a file, a folder or a disc). */
    pick?: 'any' | 'file' | 'folder'
    /** The id of the text that explains it. */
    describedby?: string
  } = $props()

  let browsing = $state(false)
</script>

<div class="flex gap-2">
  <Input {id} class="font-mono" {placeholder} {required} aria-describedby={describedby} bind:value />
  <Button type="button" variant="outline" onclick={() => (browsing = true)}>
    <FolderOpenIcon />Browse
  </Button>
</div>
{#if browsing}
  <FileBrowser
    start={value}
    {pick}
    onchoose={(path) => {
      value = path
      browsing = false
    }}
    onclose={() => (browsing = false)}
  />
{/if}
