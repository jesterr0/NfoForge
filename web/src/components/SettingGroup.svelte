<script lang="ts">
  // A table of a profile: a row for each setting, then its tables (each tracker, each torrent client), folded away one
  // level down so a section of eighteen trackers stays short.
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
    footer,
  }: {
    group: Group
    edits: Record<string, unknown>
    depth?: number
    filtering?: boolean
    /** Shown beside a table's title, folded or not. */
    summary?: Snippet<[Group]>
    /** Under a table's settings, when it is unfolded. */
    footer?: Snippet<[Group]>
  } = $props()

  // which tables are unfolded, kept here so a save, which brings the form anew, does not fold them
  let unfolded = $state<Record<string, boolean>>({})
  const edited = (g: Group): number =>
    g.fields.filter((f) => f.path in edits).length + g.groups.reduce((n, child) => n + edited(child), 0)
</script>

{#if group.fields.length}
  <div class={['divide-y', depth === 0 && 'overflow-clip rounded-lg border bg-card']}>
    {#each group.fields as field (field.path)}<SettingInput {field} bind:edits />{/each}
  </div>
{/if}
{#if depth === 0 && group.groups.length}
  <div class="divide-y overflow-clip rounded-lg border bg-card">
    {#each group.groups as child (child.path)}
      <details
        open={filtering || (unfolded[child.path] ?? group.groups.length === 1)}
        ontoggle={(e) => {
          if (!filtering) unfolded[child.path] = e.currentTarget.open
        }}
      >
        <summary class="cursor-pointer px-4 py-2.5 font-medium select-none hover:bg-accent">
          {child.title}
          {@render summary?.(child)}
          {#if edited(child)}<span class="ml-2 text-xs text-primary">{edited(child)} changed</span>{/if}
        </summary>
        <div class="border-t bg-background/40">
          <SettingGroup group={child} bind:edits depth={depth + 1} {filtering} />
          {@render footer?.(child)}
        </div>
      </details>
    {/each}
  </div>
{:else}
  {#each group.groups as child (child.path)}
    <section aria-label={child.title}>
      <h4 class="border-y bg-muted/50 px-4 py-1.5 text-xs font-medium text-muted-foreground">{child.title}</h4>
      <SettingGroup group={child} bind:edits depth={depth + 1} {filtering} />
    </section>
  {/each}
{/if}
