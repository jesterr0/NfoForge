<script lang="ts">
  // A short list of names, each with a value.
  import PlusIcon from '@lucide/svelte/icons/plus'
  import XIcon from '@lucide/svelte/icons/x'
  import { tick, untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'

  let {
    label,
    help,
    names,
    value = $bindable({}),
  }: { label: string; help: string; names: string; value: Record<string, string> } = $props()

  const id = $props.id()
  let list: HTMLUListElement
  // kept as rows: a name being typed may be empty, or another's, for a moment
  let rows = $state(untrack(() => Object.entries(value)))
  const put = () => (value = Object.fromEntries(rows.filter(([name]) => name.trim()).map(([k, v]) => [k.trim(), v])))

  async function add() {
    rows.push(['', ''])
    await tick()
    list.lastElementChild?.querySelector('input')?.focus()
  }
</script>

<div role="group" aria-labelledby="{id}-label" aria-describedby="{id}-help" class="space-y-1.5">
  <p id="{id}-label" class="text-sm font-medium">{label}</p>
  <p id="{id}-help" class="text-sm text-muted-foreground">{help}</p>
  <ul bind:this={list} class="space-y-2">
    {#each rows as row, index (index)}
      <li class="flex items-center gap-2">
        <Input
          class="max-w-48 font-mono"
          aria-label="Name"
          placeholder={names}
          spellcheck="false"
          bind:value={row[0]}
          oninput={put}
        />
        <Input aria-label="Value" placeholder="Value" bind:value={row[1]} oninput={put} />
        <Button
          variant="ghost"
          size="icon"
          aria-label="Remove {row[0] || 'this one'}"
          onclick={() => {
            rows.splice(index, 1)
            put()
          }}
        >
          <XIcon />
        </Button>
      </li>
    {/each}
  </ul>
  <Button variant="outline" size="sm" onclick={add}><PlusIcon />Add</Button>
</div>
