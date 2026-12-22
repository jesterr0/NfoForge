<script lang="ts">
  // Which episode each file is. Only for a series; what cannot be told from the file names is asked here.
  import type { Release } from '$lib/release.svelte'
  import PartCard from './PartCard.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.episodes)
  const files = $derived(at.details.files ?? [])
  const two = (n: number) => String(n).padStart(2, '0')
</script>

<PartCard title="Episodes" states={[at.state]} summary={files.length === 1 ? '1 file' : `${files.length} files`}>
  <PartProblem {release} part="episodes" />
  {#if files.length}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
    <div class="max-h-96 overflow-auto rounded-md border" tabindex="0" role="region" aria-label="Episodes">
      <table class="w-full text-left text-sm">
        <thead class="border-b text-muted-foreground">
          <tr>
            <th scope="col" class="px-3 py-1.5 font-medium">File</th>
            <th scope="col" class="px-3 py-1.5 font-medium">Episode</th>
            <th scope="col" class="px-3 py-1.5 font-medium">Title</th>
          </tr>
        </thead>
        <tbody>
          {#each files as file (file.file)}
            <tr class="border-b last:border-0">
              <td class="px-3 py-1.5 font-mono text-xs break-all">{file.file}</td>
              <td class="px-3 py-1.5 whitespace-nowrap tabular-nums">
                S{two(file.season)}{file.episodes.map((n) => `E${two(n)}`).join('')}
              </td>
              <td class="px-3 py-1.5">{file.name ?? ''}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</PartCard>
