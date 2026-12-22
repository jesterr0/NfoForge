<script lang="ts">
  // What looks odd about a part but stops nothing.
  let { notes }: { notes: string[] } = $props()
</script>

{#if notes.length}
  <ul class="space-y-1 rounded-md border border-warning/60 p-3 text-sm">
    {#each notes as note (note)}<li class="wrap-anywhere">{note}</li>{/each}
  </ul>
{/if}
