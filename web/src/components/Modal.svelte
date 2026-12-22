<script lang="ts">
  // A dialog over the page: a title, its content, and how it closes (Esc, a click outside, or its buttons).
  import type { Snippet } from 'svelte'
  import { onMount } from 'svelte'

  let {
    title,
    class: width = 'w-[min(30rem,calc(100vw-2rem))]',
    onclose,
    children,
  }: { title: string; class?: string; onclose: () => void; children: Snippet } = $props()

  const id = $props.id()
  let dialog: HTMLDialogElement
  onMount(() => dialog.showModal())
  // `closedby` is newer than Svelte's types
  const light = { closedby: 'any' } as Record<string, string>
</script>

<dialog
  bind:this={dialog}
  class={[
    'm-auto rounded-lg border bg-card p-0 text-foreground shadow-lg overscroll-contain backdrop:overflow-hidden backdrop:overscroll-contain backdrop:bg-black/50',
    width,
  ]}
  aria-labelledby={id}
  {...light}
  {onclose}
>
  <div class="flex max-h-[80vh] flex-col">
    <h1 {id} class="border-b bg-muted/50 px-4 py-3 font-semibold">{title}</h1>
    {@render children()}
  </div>
</dialog>
