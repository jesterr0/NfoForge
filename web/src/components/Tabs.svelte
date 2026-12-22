<script lang="ts" generics="T extends { name: string }">
  // A row of tabs that scrolls sideways when they do not fit. The arrow keys, Home and End move between them.
  import type { Snippet } from 'svelte'

  let {
    items,
    value = $bindable(),
    label,
    prefix,
    tab,
  }: {
    items: T[]
    /** The open tab's item, by name. */
    value: string
    label: string
    /** Each tab's id is this and its name, for its panel's aria-labelledby. */
    prefix: string
    tab: Snippet<[T]>
  } = $props()

  let list = $state<HTMLElement>()

  function select(name: string) {
    value = name
    document.getElementById(`${prefix}-${name}`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }

  function onkeydown(e: KeyboardEvent) {
    const at = items.findIndex((item) => item.name === value)
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: items.length - 1 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    const next = (to + items.length) % items.length
    select(items[next].name)
    ;(list?.children[next] as HTMLElement | undefined)?.focus()
  }
</script>

<div
  bind:this={list}
  class="flex overflow-x-auto border-b [scrollbar-width:none]"
  role="tablist"
  aria-label={label}
  tabindex="-1"
  {onkeydown}
>
  {#each items as item (item.name)}
    <button
      type="button"
      role="tab"
      id="{prefix}-{item.name}"
      class="relative flex-none px-3 py-2 text-muted-foreground hover:text-foreground aria-selected:text-foreground aria-selected:after:absolute aria-selected:after:inset-x-0 aria-selected:after:bottom-0 aria-selected:after:border-b-2 aria-selected:after:border-primary"
      aria-selected={value === item.name}
      tabindex={value === item.name ? 0 : -1}
      onclick={() => select(item.name)}
    >
      {@render tab(item)}
    </button>
  {/each}
</div>
