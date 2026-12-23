<script lang="ts">
  // A name written with tokens, and what it makes of the example release.
  import BracesIcon from '@lucide/svelte/icons/braces'
  import { tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import type { SettingField, UserToken } from '$lib/api'
  import Modal from './Modal.svelte'
  import TokenList from './TokenList.svelte'

  let {
    field,
    edits = $bindable(),
    example,
    own = [],
  }: {
    field: SettingField
    edits: Record<string, unknown>
    /** Undefined: this one has no example. */
    example?: string
    own?: UserToken[]
  } = $props()

  const id = $derived(`setting-${field.path}`)
  const edited = $derived(field.path in edits)
  const current = $derived(String((edited ? edits[field.path] : field.value) ?? ''))
  let input: HTMLTextAreaElement
  let picking = $state(false)

  function put(value: string) {
    // a name is one line, however it was pasted
    const line = value.replace(/\s*\n\s*/g, ' ')
    if (line === field.value) delete edits[field.path]
    else edits[field.path] = line
  }

  async function insert(name: string) {
    const { selectionStart: start, selectionEnd: end } = input
    const token = `{${name}}`
    put(current.slice(0, start) + token + current.slice(end))
    picking = false
    await tick()
    input.focus()
    input.setSelectionRange(start + token.length, start + token.length)
  }
</script>

<div class="space-y-1.5">
  <div class="flex items-end justify-between gap-3">
    <label for={id} class={['text-sm', edited ? 'font-medium' : 'text-muted-foreground']}>
      {field.label}{edited ? ' •' : ''}
    </label>
    <Button variant="ghost" size="sm" class="h-7" onclick={() => (picking = true)}><BracesIcon />Insert a token</Button>
  </div>
  <textarea
    bind:this={input}
    {id}
    class="field-sizing-content block min-h-9 w-full resize-none rounded-md border border-input bg-transparent dark:bg-input/30 px-2.5 py-1.5 font-mono text-sm wrap-anywhere"
    rows="2"
    spellcheck="false"
    aria-describedby="{id}-help {id}-example"
    value={current}
    onkeydown={(e) => e.key === 'Enter' && e.preventDefault()}
    oninput={(e) => put(e.currentTarget.value)}></textarea>
  {#if field.help}<p id="{id}-help" class="text-xs text-muted-foreground">{field.help}</p>{/if}
  {#if example !== undefined}
    <p id="{id}-example" class="flex gap-2 rounded-md bg-muted/60 px-2.5 py-1.5 text-sm">
      <span class="shrink-0 text-muted-foreground">Example</span>
      <span class="min-w-0 wrap-anywhere">{example || '(nothing)'}</span>
    </p>
  {/if}
</div>

{#if picking}
  <Modal title="Insert a token" class="w-[min(36rem,calc(100vw-2rem))]" onclose={() => (picking = false)}>
    <TokenList files {own} autofocus onpick={insert} />
  </Modal>
{/if}
