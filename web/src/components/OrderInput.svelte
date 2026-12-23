<script lang="ts">
  // A list put in order: dragged by its handle, or moved with the buttons. The list only changes when the item is
  // dropped; until then a line shows where it would go.
  import ArrowDownIcon from '@lucide/svelte/icons/arrow-down'
  import ArrowUpIcon from '@lucide/svelte/icons/arrow-up'
  import GripVerticalIcon from '@lucide/svelte/icons/grip-vertical'
  import { tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'

  let { value, label, onchange }: { value: string[]; label: string; onchange: (value: string[]) => void } = $props()

  let list: HTMLOListElement
  let drag = $state<{ from: number; to: number; pointer: number; startY: number; dy: number } | null>(null)
  let announced = $state('')

  function move(from: number, to: number) {
    if (to < 0 || to >= value.length || to === from) return
    const next = [...value]
    const [item] = next.splice(from, 1)
    next.splice(to, 0, item)
    onchange(next)
    announced = `${item}, ${to + 1} of ${next.length}`
  }

  async function step(e: MouseEvent & { currentTarget: HTMLButtonElement }, from: number, by: -1 | 1) {
    const row = e.currentTarget.closest('li')
    move(from, from + by)
    await tick()
    // the button that was pressed keeps the focus, or its neighbour once it can go no further
    const buttons = row?.querySelectorAll<HTMLButtonElement>('button[data-step]')
    const pressed = buttons?.[by === -1 ? 0 : 1]
    ;(pressed?.disabled ? buttons?.[by === -1 ? 1 : 0] : pressed)?.focus({ preventScroll: true })
    row?.scrollIntoView({ block: 'nearest' })
  }

  function down(e: PointerEvent & { currentTarget: HTMLElement }, index: number) {
    if (e.button !== 0 || drag) return
    e.currentTarget.setPointerCapture(e.pointerId)
    drag = { from: index, to: index, pointer: e.pointerId, startY: e.clientY, dy: 0 }
  }

  function moved(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.pointer) return
    drag.dy = e.clientY - drag.startY
    const y = e.clientY - list.getBoundingClientRect().top - list.clientTop
    const rows = [...list.children] as HTMLElement[]
    // the gap it would drop into, then the place that leaves it at once it is taken out of its own
    let gap = rows.findIndex((row) => y < row.offsetTop + row.offsetHeight / 2)
    if (gap === -1) gap = rows.length
    drag.to = gap > drag.from ? gap - 1 : gap
  }

  function up(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.pointer) return
    const { from, to } = drag
    drag = null
    move(from, to)
  }

  function lost(e: PointerEvent) {
    if (drag?.pointer === e.pointerId) drag = null
  }
</script>

<svelte:window
  onkeydown={(e) => {
    if (e.key === 'Escape' && drag) {
      e.preventDefault()
      drag = null
      announced = 'Move cancelled'
    }
  }}
/>

<ol bind:this={list} class="relative max-w-md divide-y rounded-lg border bg-card" aria-label={label}>
  {#each value as item, index (item)}
    {const dragged = $derived(drag?.from === index)}
    {const target = $derived(drag && drag.to === index && drag.to !== drag.from)}
    <li
      class={[
        'flex items-center gap-2 py-1 pr-1 pl-2',
        dragged && 'pointer-events-none relative z-10 bg-accent shadow-md',
        target && drag!.to < drag!.from && 'shadow-[inset_0_2px_0_var(--primary)]',
        target && drag!.to > drag!.from && 'shadow-[inset_0_-2px_0_var(--primary)]',
      ]}
      style:translate={dragged ? `0 ${drag!.dy}px` : undefined}
    >
      <!-- the buttons do the same from the keyboard, so the handle is for the pointer only -->
      <span
        class={['touch-none p-1 text-muted-foreground select-none', drag ? 'cursor-grabbing' : 'cursor-grab']}
        aria-hidden="true"
        onpointerdown={(e) => down(e, index)}
        onpointermove={moved}
        onpointerup={up}
        onpointercancel={lost}
        onlostpointercapture={lost}
      >
        <GripVerticalIcon class="size-4" />
      </span>
      <span class="w-6 text-right text-xs text-muted-foreground tabular-nums">{index + 1}</span>
      <span class="min-w-0 flex-1 truncate">{item}</span>
      <Button
        data-step
        variant="ghost"
        size="icon"
        class="size-7"
        aria-label="Move {item} up"
        disabled={index === 0}
        onclick={(e) => step(e as never, index, -1)}
      >
        <ArrowUpIcon />
      </Button>
      <Button
        data-step
        variant="ghost"
        size="icon"
        class="size-7"
        aria-label="Move {item} down"
        disabled={index === value.length - 1}
        onclick={(e) => step(e as never, index, 1)}
      >
        <ArrowDownIcon />
      </Button>
    </li>
  {/each}
</ol>
<p class="sr-only" role="status">{announced}</p>
