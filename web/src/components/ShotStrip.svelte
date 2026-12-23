<script lang="ts">
  // The chosen screenshots in a row; each opens in full in a tab of its own.
  let { shots }: { shots: { url: string; name: string; shown?: string }[] } = $props()
</script>

<ol class="flex gap-2 overflow-x-auto pb-2">
  {#each shots as shot, i (i)}
    <li class="flex-none">
      <a href={shot.url} target="_blank" rel="noopener" title={shot.name}>
        <img
          src={shot.shown ?? shot.url}
          referrerpolicy="no-referrer"
          alt={shot.name}
          loading="lazy"
          class="h-24 w-auto min-w-24 rounded"
        />
      </a>
    </li>
  {/each}
</ol>
