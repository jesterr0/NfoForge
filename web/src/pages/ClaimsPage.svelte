<script lang="ts">
  // What there is to do for the group: the member's claims and the requests nobody has claimed, by Enc0re site.
  import ExternalLinkIcon from '@lucide/svelte/icons/external-link'
  import { Button } from '$lib/components/ui/button'
  import { api, type GroupWork } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import Loader from '../components/Loader.svelte'

  let { name }: { name: string } = $props()

  type Row = { title: string; season: number | null; variant: string; url: string }

  let busy = $state('')
  let error = $state('')

  const what = (row: Row) =>
    [row.season === null ? '' : `Season ${row.season}`, row.variant].filter(Boolean).join(' · ')
  const date = (iso: string) => new Date(iso).toLocaleDateString(undefined, { dateStyle: 'medium' })
  const soon = (iso: string) => new Date(iso).getTime() - Date.now() < 3 * 24 * 3600 * 1000

  async function renew(site: GroupWork, claim: number, reload: (quiet?: boolean) => void) {
    busy = `${site.site}/${claim}`
    error = ''
    try {
      await api.renewClaim(name, site.site, claim)
      reload(true)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = ''
    }
  }
</script>

{#snippet title(row: Row)}
  <span class="min-w-0 flex-1 basis-60">
    {#if row.url}
      <a class="font-medium wrap-anywhere hover:underline" href={row.url} target="_blank" rel="noreferrer">
        {row.title}<ExternalLinkIcon class="ml-1 inline size-3.5 text-muted-foreground" aria-hidden="true" />
        <span class="sr-only">(opens in a new tab)</span>
      </a>
    {:else}
      <span class="font-medium wrap-anywhere">{row.title}</span>
    {/if}
    {#if what(row)}<span class="block text-sm text-muted-foreground">{what(row)}</span>{/if}
  </span>
{/snippet}

<Loader load={() => api.claims(name)}>
  {#snippet children(sites, reload)}
    {#if error}<p class="mb-4 text-destructive" role="alert">{error}</p>{/if}
    {#if !sites.length}
      <p class="rounded-lg border border-dashed p-8 text-center text-muted-foreground">
        No Enc0re site is set up.
        <a class="text-primary hover:underline" href={router.href('settings', 'enc0re')}>
          Add your group's in Settings
        </a>
      </p>
    {/if}
    <div class="space-y-6">
      {#each sites as site (site.site)}
        <section class="space-y-3" aria-label={site.name}>
          <h2 class="text-lg font-semibold">
            <a class="hover:underline" href={site.url} target="_blank" rel="noreferrer">{site.name}</a>
          </h2>
          {#if site.error}
            <p class="text-destructive" role="alert">{site.error}</p>
          {:else}
            <div class="grid gap-4 lg:grid-cols-2">
              <div class="rounded-lg border bg-card">
                <h3 class="border-b px-4 py-3 font-medium">Your claims</h3>
                {#if site.claims.length}
                  <ul class="divide-y">
                    {#each site.claims as claim (claim.id)}
                      <li class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                        {@render title(claim)}
                        {#if claim.expires}
                          <span class={['text-sm', soon(claim.expires) ? 'text-warning' : 'text-muted-foreground']}>
                            Until {date(claim.expires)}
                          </span>
                          <Button
                            size="sm"
                            variant="outline"
                            aria-label="Renew {claim.title}"
                            disabled={Boolean(busy)}
                            onclick={() => renew(site, claim.id, reload)}
                          >
                            {busy === `${site.site}/${claim.id}` ? 'Renewing…' : 'Renew'}
                          </Button>
                        {/if}
                      </li>
                    {/each}
                  </ul>
                {:else}
                  <p class="p-4 text-muted-foreground">None now.</p>
                {/if}
              </div>
              <div class="rounded-lg border bg-card">
                <h3 class="border-b px-4 py-3 font-medium">Open requests</h3>
                {#if site.requests.length}
                  <ul class="divide-y">
                    {#each site.requests as wanted, i (i)}
                      <li class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                        {@render title(wanted)}
                        <span class="text-right text-sm text-muted-foreground">
                          {wanted.source}
                          {#if wanted.reward}<span class="block text-foreground">{wanted.reward}</span>{/if}
                        </span>
                      </li>
                    {/each}
                  </ul>
                {:else}
                  <p class="p-4 text-muted-foreground">None that nobody has claimed.</p>
                {/if}
              </div>
            </div>
          {/if}
        </section>
      {/each}
    </div>
  {/snippet}
</Loader>
