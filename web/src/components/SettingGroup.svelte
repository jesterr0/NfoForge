<script lang="ts">
  // A table of a profile: its settings, then its tables (each tracker, each torrent client), folded away one level
  // down so a section of eighteen trackers stays short.
  import type { SettingGroup as Group } from '$lib/api'
  import SettingGroup from './SettingGroup.svelte'
  import SettingInput from './SettingInput.svelte'

  let {
    group,
    edits = $bindable(),
    depth = 0,
    match = () => true,
    filtering = false,
  }: {
    group: Group
    edits: Record<string, unknown>
    depth?: number
    match?: (label: string, path: string) => boolean
    filtering?: boolean
  } = $props()

  const fields = $derived(group.fields.filter((f) => match(f.label, f.path)))
  const edited = (g: Group): number =>
    g.fields.filter((f) => f.path in edits).length + g.groups.reduce((n, child) => n + edited(child), 0)
  const shown = (g: Group): boolean =>
    g.fields.some((f) => match(f.label, f.path)) || g.groups.some((child) => shown(child))
</script>

{#if fields.length}
  <div class="grid gap-x-6 gap-y-3 sm:grid-cols-2">
    {#each fields as field (field.path)}
      <div class={{ 'sm:col-span-2': field.kind === 'json' }}>
        <SettingInput {field} bind:edits />
      </div>
    {/each}
  </div>
{/if}
{#each group.groups.filter(shown) as child (child.path)}
  {#if depth === 0}
    <details class="rounded-lg border bg-card" open={filtering || group.groups.length === 1}>
      <summary class="cursor-pointer px-4 py-2.5 font-medium select-none">
        {child.title}
        {#if edited(child)}<span class="ml-2 text-xs text-primary">{edited(child)} changed</span>{/if}
      </summary>
      <div class="space-y-4 border-t px-4 py-4">
        <SettingGroup group={child} bind:edits depth={depth + 1} {match} {filtering} />
      </div>
    </details>
  {:else}
    <fieldset class="space-y-3 rounded-md border px-4 pt-1 pb-4">
      <legend class="px-1 text-sm font-medium">{child.title}</legend>
      <SettingGroup group={child} bind:edits depth={depth + 1} {match} {filtering} />
    </fieldset>
  {/if}
{/each}
