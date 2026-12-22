<script lang="ts">
  // Asks Radarr, Sonarr and Scryer who they are, with the address and key as they are on the form, saved or not.
  import { Button } from '$lib/components/ui/button'
  import { api, type SettingGroup } from '$lib/api'

  let { name, group, edits }: { name: string; group: SettingGroup; edits: Record<string, unknown> } = $props()

  let busy = $state('')
  let said = $state<Record<string, { text: string; failed: boolean }>>({})

  const rows = $derived(
    group.groups.map((library) => {
      const url = library.fields.find((f) => f.key === 'url')
      const key = library.fields.find((f) => f.key === 'api_key')
      return {
        which: library.path.split('.').at(-1) ?? '',
        title: library.title,
        url: String((url && (edits[url.path] ?? url.value)) ?? ''),
        // the saved one is never sent to the page, and is used when this is blank
        key: String((key && edits[key.path]) ?? ''),
      }
    }),
  )

  async function test(row: (typeof rows)[number]) {
    busy = row.which
    delete said[row.which]
    try {
      const { found } = await api.testLibrary(name, row.which, row.url, row.key)
      said[row.which] = { text: `${found} answers.`, failed: false }
    } catch (err) {
      said[row.which] = { text: err instanceof Error ? err.message : String(err), failed: true }
    } finally {
      busy = ''
    }
  }
</script>

<p class="max-w-prose text-muted-foreground">
  A release that one of them has in its library gets its title and IDs from there. Everything else is searched for on
  TMDB, as before.
</p>
{#each rows as row (row.which)}
  {#if row.url}
    <div class="flex flex-wrap items-center gap-3">
      <Button variant="outline" size="sm" disabled={Boolean(busy)} onclick={() => test(row)}>
        {busy === row.which ? 'Asking…' : `Test ${row.title}`}
      </Button>
      <p class={['text-sm', said[row.which]?.failed ? 'text-destructive' : 'text-muted-foreground']} role="status">
        {said[row.which]?.text ?? ''}
      </p>
    </div>
  {/if}
{/each}
