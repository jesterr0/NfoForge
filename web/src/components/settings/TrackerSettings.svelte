<script lang="ts">
  // The trackers, the ones set up first, and apart from them the order uploads go in.
  import type { SettingGroup as Group, Tracker } from '$lib/api'
  import { valueOf, type SectionProps } from '$lib/form'
  import OrderInput from '../OrderInput.svelte'
  import SettingGroup from '../SettingGroup.svelte'

  let { group, edits = $bindable(), trackers }: SectionProps & { trackers: Tracker[] } = $props()

  const ORDER = 'tracker.settings.tracker_order'
  const order = $derived(group.groups.flatMap((g) => g.fields).find((f) => f.path === ORDER))
  const tables = $derived(group.groups.filter((g) => !g.fields.some((f) => f.path === ORDER)))
  const known = $derived(new Map(trackers.map((t) => [t.name, t])))
  const ready = (title: string) => known.get(title)?.credentials !== 'none'
  const only = (groups: Group[]): Group => ({ ...group, fields: [], groups })

  const every = $derived((valueOf(order, edits) ?? []) as string[])
  let all = $state(false)
  const shown = $derived(all || !trackers.length ? every : every.filter(ready))

  // the shown ones change places among themselves; the rest stay where they are
  function reorder(next: string[]) {
    if (!order) return
    const moved = [...next]
    const whole = every.map((name) => (shown.includes(name) ? (moved.shift() ?? name) : name))
    if (JSON.stringify(whole) === JSON.stringify(order.value)) delete edits[ORDER]
    else edits[ORDER] = whole
  }

  const credentials: Record<string, string> = { set: 'ready', none: 'not set up' }
</script>

{#snippet summary(table: Group)}
  {const tracker = $derived(known.get(table.title))}
  {#if tracker}
    <span class="ml-2 font-mono text-xs font-normal text-muted-foreground">{tracker.code}</span>
    <span
      class={[
        'ml-2 text-xs font-normal',
        tracker.credentials === 'set'
          ? 'text-success'
          : tracker.credentials === 'none'
            ? 'text-muted-foreground'
            : 'text-warning',
      ]}
    >
      {credentials[tracker.credentials] ?? `${tracker.credentials} credentials`}
    </span>
    {#if !tracker.uploads}<span class="ml-2 text-xs font-normal text-warning">uploads off</span>{/if}
  {/if}
{/snippet}

<div class="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_17rem]">
  <div class="space-y-6">
    {#if !trackers.length}
      <SettingGroup group={only(tables)} bind:edits {summary} />
    {:else}
      {const mine = $derived(tables.filter((t) => ready(t.title)))}
      {const others = $derived(tables.filter((t) => !ready(t.title)))}
      <section class="space-y-2" aria-labelledby="trackers-ready">
        <h3 id="trackers-ready" class="text-sm font-medium text-muted-foreground">Yours ({mine.length})</h3>
        {#if mine.length}
          <SettingGroup group={only(mine)} bind:edits {summary} />
        {:else}
          <p class="text-muted-foreground">None yet: open one below and fill in its login.</p>
        {/if}
      </section>
      {#if others.length}
        <section class="space-y-2" aria-labelledby="trackers-other">
          <h3 id="trackers-other" class="text-sm font-medium text-muted-foreground">Not set up ({others.length})</h3>
          <SettingGroup group={only(others)} bind:edits {summary} />
        </section>
      {/if}
    {/if}
  </div>
  {#if order}
    <aside class="space-y-3 rounded-lg border border-dashed p-4 xl:sticky xl:top-4" aria-labelledby="upload-order">
      <div>
        <h3 id="upload-order" class="font-medium">
          Upload order{#if ORDER in edits}<span class="ml-2 text-xs text-primary">changed</span>{/if}
        </h3>
        <p class="mt-0.5 text-xs text-muted-foreground">Uploads go to your trackers one after another, top first.</p>
      </div>
      {#if shown.length}<OrderInput value={shown} label="Upload order" onchange={reorder} />{/if}
      {#if trackers.length && every.length > every.filter(ready).length}
        <button
          type="button"
          class="text-sm text-primary hover:underline"
          aria-expanded={all}
          onclick={() => (all = !all)}
        >
          {all ? 'Only the ones set up' : 'Show every tracker'}
        </button>
      {/if}
    </aside>
  {/if}
</div>
