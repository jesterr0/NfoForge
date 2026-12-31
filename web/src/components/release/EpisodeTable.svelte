<script lang="ts">
  // Files and the episodes they are, each to be changed in its row.
  import type { DraftEpisode } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import EpisodeBulk from './EpisodeBulk.svelte'
  import EpisodeRow from './EpisodeRow.svelte'

  let { release, files, label }: { release: Release; files: DraftEpisode[]; label: string } = $props()

  const details = $derived(release.parts.episodes.details)
  const seasons = $derived([...new Set((details.files ?? []).flatMap((file) => file.season ?? []))])
</script>

<div class="@container space-y-2">
  {#if files.length > 1}<EpisodeBulk {release} {files} />{/if}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
  <div class="well max-h-[32rem] overflow-auto rounded-md border" tabindex="0" role="region" aria-label={label}>
    <table class="w-full bg-inherit text-left text-sm @max-2xl:block">
      <thead class="sticky top-0 z-10 border-b bg-inherit text-muted-foreground @max-2xl:hidden">
        <tr>
          <th scope="col" class="px-3 py-1.5 font-medium">File</th>
          <th scope="col" class="px-2 py-1.5 font-medium">Season</th>
          <th scope="col" class="px-2 py-1.5 font-medium">Episodes</th>
          <th scope="col" class="w-2/5 px-3 py-1.5 font-medium">Title</th>
        </tr>
      </thead>
      <tbody class="@max-2xl:block">
        {#each files as file (file.file)}
          <EpisodeRow
            {release}
            {file}
            season={seasons.length === 1 ? seasons[0] : null}
            listed={Boolean(details.orders?.length)}
          />
        {/each}
      </tbody>
    </table>
  </div>
  <p class="text-sm text-muted-foreground">A file with several episodes takes 1-2 or 1,3.</p>
</div>
