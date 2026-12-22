<script lang="ts">
  // A table of a profile: its settings, then its tables (each tracker, each torrent client), folded away one level
  // down so a section of eighteen trackers stays short.
  import type { Snippet } from 'svelte'
  import type { SettingGroup as Group } from '$lib/api'
  import SettingGroup from './SettingGroup.svelte'
  import SettingInput from './SettingInput.svelte'

  let {
    group,
    edits = $bindable(),
    depth = 0,
    filtering = false,
    summary,
  }: {
    group: Group
    edits: Record<string, unknown>
    depth?: number
    filtering?: boolean
    /** Shown beside a table's title, folded or not. */
    summary?: Snippet<[Group]>
  } = $props()

  // which tables are unfolded, kept here so a save, which brings the form anew, does not fold them
  let unfolded = $state<Record<string, boolean>>({})
  const edited = (g: Group): number =>
    g.fields.filter((f) => f.path in edits).length + g.groups.reduce((n, child) => n + edited(child), 0)
</script>

{#if group.fields.length}
  <div class="grid gap-x-6 gap-y-3 sm:grid-cols-2">
    {#each group.fields as field (field.path)}
      <div class={{ 'sm:col-span-2': field.kind === 'json' || field.kind === 'order' || Boolean(field.browse) }}>
        <SettingInput {field} bind:edits />
      </div>
    {/each}
  </div>
{/if}
{#each group.groups as child (child.path)}
  {#if depth === 0}
    <details
      class="rounded-lg border bg-card"
      open={filtering || (unfolded[child.path] ?? group.groups.length === 1)}
      ontoggle={(e) => {
        if (!filtering) unfolded[child.path] = e.currentTarget.open
      }}
    >
      <summary class="cursor-pointer px-4 py-2.5 font-medium select-none">
        {child.title}
        {@render summary?.(child)}
        {#if edited(child)}<span class="ml-2 text-xs text-primary">{edited(child)} changed</span>{/if}
      </summary>
      <div class="space-y-4 border-t px-4 py-4">
        <SettingGroup group={child} bind:edits depth={depth + 1} {filtering} />
      </div>
    </details>
  {:else}
    <fieldset class="space-y-3 rounded-md border px-4 pt-1 pb-4">
      <legend class="px-1 text-sm font-medium">{child.title}</legend>
      <SettingGroup group={child} bind:edits depth={depth + 1} {filtering} />
    </fieldset>
  {/if}
{/each}
