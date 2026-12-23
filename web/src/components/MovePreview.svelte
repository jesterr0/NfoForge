<script lang="ts">
  // What happens to the files once the question is answered with yes.
  import FolderInputIcon from '@lucide/svelte/icons/folder-input'
  import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert'
  import type { FileMove } from '$lib/api'

  let { move }: { move: FileMove } = $props()

  const size = (bytes: number) =>
    bytes >= 2 ** 40 ? `${(bytes / 2 ** 40).toFixed(2)} TiB` : `${(bytes / 2 ** 30).toFixed(1)} GiB`
  const files = $derived(`${move.files} ${move.files === 1 ? 'file' : 'files'}`)
  const tight = $derived(move.copies && move.free !== null && move.free < move.bytes)
</script>

<div class="flex gap-2 rounded-md border bg-muted/30 p-3 text-sm">
  <FolderInputIcon class="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
  <div class="min-w-0 space-y-1">
    {#if move.files}
      <p class="wrap-anywhere">
        If you say yes, {files}{move.bytes ? ` (${size(move.bytes)})` : ''} go to
        <span class="font-mono text-xs">{move.folder}</span>
      </p>
      <p class="text-muted-foreground">
        {#if move.copies}
          That is another drive, so they are copied and then removed here, which takes a while.
          {#if move.free !== null}It has {size(move.free)} free.{/if}
        {:else}
          That is the same drive, so it takes no time and no extra space.
        {/if}
        They keep their names until you press Upload; the Names card shows the new ones.
      </p>
      {#if tight}
        <p class="flex gap-1.5 font-medium text-warning">
          <TriangleAlertIcon class="mt-0.5 size-4 shrink-0" aria-hidden="true" />There is not enough room for them.
        </p>
      {/if}
    {:else}
      <p class="wrap-anywhere">
        Nothing is moved: the encodes are in <span class="font-mono text-xs">{move.folder}</span> already.
      </p>
    {/if}
  </div>
</div>
