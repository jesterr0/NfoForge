<script lang="ts">
  // The title clean-up rules: a row each, applied top to bottom.
  import ArrowDownIcon from '@lucide/svelte/icons/arrow-down'
  import ArrowRightIcon from '@lucide/svelte/icons/arrow-right'
  import ArrowUpIcon from '@lucide/svelte/icons/arrow-up'
  import PlusIcon from '@lucide/svelte/icons/plus'
  import TrashIcon from '@lucide/svelte/icons/trash-2'
  import { tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { Rule } from '$lib/api'

  let {
    value,
    initial,
    label,
    wrong = null,
    onchange,
  }: {
    value: Rule[]
    /** The rules NfoForge comes with. */
    initial: Rule[]
    label: string
    /** The number of a rule the server refused. */
    wrong?: number | null
    onchange: (value: Rule[]) => void
  } = $props()

  const id = $props.id()
  let list: HTMLOListElement
  let announced = $state('')
  const custom = $derived(JSON.stringify(value) !== JSON.stringify(initial))
  const PLAIN = '[unidecode]'

  const put = (index: number, rule: Rule) => onchange(value.map((old, i) => (i === index ? rule : old)))

  async function move(from: number, to: number) {
    const next = [...value]
    const [rule] = next.splice(from, 1)
    next.splice(to, 0, rule)
    onchange(next)
    announced = `Rule moved to ${to + 1} of ${next.length}`
    await tick()
    // the button moves with its rule, so pressing it again moves the same one; at an end, its neighbour takes over
    const buttons = list.children[to]?.querySelectorAll<HTMLButtonElement>('button[data-step]')
    const pressed = buttons?.[to < from ? 0 : 1]
    ;(pressed?.disabled ? buttons?.[to < from ? 1 : 0] : pressed)?.focus()
  }

  async function add() {
    onchange([...value, ['', '']])
    await tick()
    list.lastElementChild?.querySelector('input')?.focus()
  }

  function remove(index: number) {
    onchange(value.filter((_, i) => i !== index))
    announced = `Rule ${index + 1} removed`
  }
</script>

<ol bind:this={list} class="divide-y rounded-md border" aria-label={label}>
  {#each value as [pattern, replacement], index (index)}
    {const plain = $derived(replacement === PLAIN)}
    <li class={['flex flex-wrap items-center gap-2 px-3 py-2', wrong === index + 1 && 'bg-destructive/10']}>
      <span class="w-5 text-right text-xs text-muted-foreground tabular-nums">{index + 1}</span>
      <div class="flex min-w-60 flex-1 items-center gap-2">
        <Input
          class="font-mono"
          aria-label="Rule {index + 1}: find"
          placeholder={plain ? 'the whole title' : 'regular expression'}
          disabled={plain && !pattern}
          spellcheck="false"
          aria-invalid={wrong === index + 1}
          value={pattern}
          oninput={(e) => put(index, [e.currentTarget.value, replacement])}
        />
        <ArrowRightIcon class="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
        <Input
          class="font-mono"
          aria-label="Rule {index + 1}: replace with"
          placeholder="nothing"
          list="{id}-special"
          spellcheck="false"
          value={replacement}
          oninput={(e) => put(index, [pattern, e.currentTarget.value])}
        />
      </div>
      <div class="ml-auto flex">
        <Button
          data-step
          variant="ghost"
          size="icon"
          class="size-7"
          aria-label="Move rule {index + 1} up"
          disabled={index === 0}
          onclick={() => move(index, index - 1)}
        >
          <ArrowUpIcon />
        </Button>
        <Button
          data-step
          variant="ghost"
          size="icon"
          class="size-7"
          aria-label="Move rule {index + 1} down"
          disabled={index === value.length - 1}
          onclick={() => move(index, index + 1)}
        >
          <ArrowDownIcon />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          class="size-7"
          aria-label="Remove rule {index + 1}"
          onclick={() => remove(index)}
        >
          <TrashIcon />
        </Button>
      </div>
    </li>
  {:else}
    <li class="px-3 py-2 text-muted-foreground">No rules: titles are used as they come.</li>
  {/each}
</ol>
<datalist id="{id}-special">
  <option value="[remove]">Nothing</option>
  <option value="[space]">A space</option>
  <option value={PLAIN}>Plain letters: é becomes e</option>
</datalist>
<div class="mt-3 flex flex-wrap gap-2">
  <Button variant="outline" size="sm" onclick={add}><PlusIcon />Add a rule</Button>
  {#if custom}<Button variant="ghost" size="sm" onclick={() => onchange(initial)}>Back to the defaults</Button>{/if}
</div>
<p class="sr-only" role="status">{announced}</p>
