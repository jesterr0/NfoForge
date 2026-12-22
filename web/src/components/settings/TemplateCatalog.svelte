<script lang="ts">
  // The NFO templates the plugin repositories have. One is read before it is added, and is the user's own from then on.
  import { onMount } from 'svelte'
  import { Button, buttonVariants } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type OfferedTemplate, type Template } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import Modal from '../Modal.svelte'

  let { taken, onadded, onclose }: { taken: string[]; onadded: (made: Template) => void; onclose: () => void } =
    $props()

  let offered = $state<OfferedTemplate[] | null>(null)
  let open = $state<{ item: OfferedTemplate; text: string } | null>(null)
  let name = $state('')
  let error = $state('')
  let busy = $state(false)

  async function act<T>(call: () => Promise<T>): Promise<T | undefined> {
    busy = true
    error = ''
    try {
      return await call()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  onMount(() => void act(async () => (offered = await api.offeredTemplates())))

  /** The template's own name, or that with the first number that is free. */
  function free(wanted: string): string {
    const used = new Set(taken.map((other) => other.toLowerCase()))
    let next = wanted
    for (let n = 2; used.has(next.toLowerCase()); n++) next = `${wanted} ${n}`
    return next
  }

  async function look(item: OfferedTemplate) {
    const found = await act(() => api.offeredTemplate(item.repository, item.name))
    if (!found) return
    open = { item, text: found.text }
    name = free(item.name)
  }

  async function add(e: SubmitEvent) {
    e.preventDefault()
    const text = open?.text
    if (text === undefined || busy) return
    const made = await act(() => api.createTemplate({ name, text }))
    if (made) onadded(made)
  }
</script>

<Modal
  title={open ? open.item.name : 'Templates from your repositories'}
  class="w-[min(48rem,calc(100vw-2rem))]"
  {onclose}
>
  {#if open}
    <form class="flex min-h-0 flex-col gap-4 p-4" onsubmit={add}>
      <!-- it can scroll, so the keyboard has to reach it -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <pre
        class="min-h-32 overflow-auto rounded-md border bg-background p-3 font-mono text-xs leading-5"
        tabindex="0"
        aria-label="Text of {open.item.name}">{open.text}</pre>
      <div class="space-y-1.5">
        <label for="offered-name" class="text-sm font-medium">Name it here</label>
        <Input id="offered-name" required autocomplete="off" bind:value={name} />
      </div>
      {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
      <div class="flex justify-end gap-2">
        <Button variant="ghost" onclick={() => ((open = null), (error = ''))}>Back</Button>
        <Button type="submit" disabled={busy}>Add it to my templates</Button>
      </div>
    </form>
  {:else}
    <div class="min-h-0 overflow-y-auto">
      {#if error}<p class="p-4 text-destructive" role="alert">{error}</p>{/if}
      {#if !offered}
        {#if !error}<p class="p-4 text-muted-foreground" role="status">Loading…</p>{/if}
      {:else}
        <ul class="divide-y">
          {#each offered as item (`${item.repository} ${item.name}`)}
            <li class="flex flex-wrap items-center gap-3 p-4">
              <div class="min-w-0 flex-1 basis-60 space-y-1">
                <p class="font-medium break-words">{item.name}</p>
                {#if item.summary}<p class="text-sm wrap-anywhere">{item.summary}</p>{/if}
                <p class="text-xs text-muted-foreground">
                  {[item.author && `by ${item.author}`, item.repository_name].filter(Boolean).join(' · ')}
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                aria-label="Look at {item.name}"
                onclick={() => look(item)}
              >
                Look
              </Button>
            </li>
          {:else}
            <li class="space-y-3 p-4">
              <p class="text-muted-foreground">
                There are none. A plugin repository can hold templates too; add one on the Plugins page.
              </p>
              <a class={buttonVariants({ variant: 'outline', size: 'sm' })} href={router.href('settings', 'plugins')}>
                Go to Plugins
              </a>
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  {/if}
</Modal>
