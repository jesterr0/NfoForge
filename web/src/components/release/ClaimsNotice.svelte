<script lang="ts">
  // Who has claimed this release on the group's Enc0re sites, and a button to claim it. Asked again when its name or
  // match may have changed. Not shown without a site.
  import { Button } from '$lib/components/ui/button'
  import { api, type ReleaseClaim } from '$lib/api'
  import type { Release } from '$lib/release.svelte'

  let { release }: { release: Release } = $props()

  let rows = $state<ReleaseClaim[]>([])
  let error = $state('')
  let busy = $state('')
  let asked = 0

  // the trackers are worked out after the match and the names, and again when one of those changes
  const at = $derived(release.parts.trackers)
  $effect(() => {
    if (at.state === 'stale' || at.state === 'working') return
    const mine = ++asked
    api.draftClaims(release.profile, release.id).then(
      (found) => {
        if (mine !== asked) return
        rows = found
        error = ''
      },
      (err) => {
        if (mine === asked) error = err instanceof Error ? err.message : String(err)
      },
    )
  })

  const until = (iso: string) =>
    iso ? ` until ${new Date(iso).toLocaleDateString(undefined, { dateStyle: 'medium' })}` : ''

  async function claim(row: ReleaseClaim) {
    busy = row.site
    error = ''
    const mine = ++asked
    try {
      const now = await api.claimDraft(release.profile, release.id, row.site)
      if (mine === asked) rows = rows.map((old) => (old.site === now.site ? now : old))
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = ''
    }
  }
</script>

{#if rows.length || error}
  <section class="space-y-2 rounded-lg border bg-card p-4" aria-label="Claims">
    {#each rows as row (row.site)}
      {const taken = $derived(Boolean(row.claim && !row.claim.mine))}
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p class={['min-w-0 flex-1 basis-60 wrap-anywhere', taken && 'font-medium text-warning']}>
          {#if row.error}
            <span class="text-warning">{row.error}</span>
          {:else if row.claim?.mine}
            You have claimed {row.work} on {row.name}{until(row.claim.expires)}.
          {:else if row.claim}
            {row.claim.member} has claimed {row.work} on {row.name}{until(row.claim.expires)}.
          {:else if row.problem}
            <span class="text-muted-foreground">Nothing to claim on {row.name}: {row.problem}</span>
          {:else if row.blocked}
            {row.name}: {row.blocked}
          {:else}
            Nobody has claimed {row.work} on {row.name}.
            {#if row.automatic && !row.warnings.length}It is claimed for you when you upload.{/if}
            {#each row.warnings as warning (warning)}<span class="block text-warning">{warning}</span>{/each}
          {/if}
        </p>
        {#if row.free || (row.claim?.mine && row.claim.expires)}
          <Button size="sm" variant="outline" disabled={Boolean(busy)} onclick={() => claim(row)}>
            {row.claim ? 'Renew' : row.warnings?.length ? 'Claim it anyway' : 'Claim it'}
          </Button>
        {/if}
      </div>
    {/each}
    {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
  </section>
{/if}
