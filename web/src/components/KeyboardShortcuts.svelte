<script lang="ts">
  // The shortcuts that work on every page, and the sheet that lists them (? anywhere but a text field). Ctrl+S is the
  // Settings page's own.
  import KeyboardIcon from '@lucide/svelte/icons/keyboard'
  import { Button } from '$lib/components/ui/button'
  import * as Dialog from '$lib/components/ui/dialog'
  import { router, type Page } from '$lib/router.svelte'
  import Kbd from './Kbd.svelte'
  import Tip from './Tip.svelte'

  let { compact = false }: { compact?: boolean } = $props()
  let open = $state(false)

  const PAGE_KEYS: Record<string, Page> = { u: 'upload', r: 'releases', p: 'presets', s: 'settings' }
  const KEYS: [string[], string][] = [
    [['G', 'U'], 'Upload'],
    [['G', 'R'], 'Releases'],
    [['G', 'P'], 'Presets'],
    [['G', 'S'], 'Settings'],
    [['/'], 'Find a release or a setting'],
    [['A'], 'Approve the release, or take that back'],
    [['Ctrl / ⌘ + Enter'], 'Upload the release'],
    [['N'], 'Go to the next release that waits'],
    [['Ctrl / ⌘ + S'], 'Save the settings'],
    [['?'], 'This list'],
  ]

  /** Presses the page's own button or link for it, if it has one that can be pressed now. */
  function press(what: 'approve' | 'upload' | 'next'): boolean {
    const found = [...document.querySelectorAll<HTMLElement>(`[data-key="${what}"]`)].find(
      (item) => item.checkVisibility() && !item.matches(':disabled'),
    )
    found?.click()
    return Boolean(found)
  }

  let gAt = 0

  function typing(target: EventTarget | null) {
    return (
      target instanceof HTMLElement &&
      (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
    )
  }

  function onkeydown(e: KeyboardEvent) {
    if (e.altKey || e.defaultPrevented || typing(e.target)) return
    if (document.querySelector('dialog[open], [role=menu]')) return
    if (e.ctrlKey || e.metaKey) {
      if (e.key === 'Enter' && !e.repeat && !open && press('upload')) e.preventDefault()
      return
    }
    if (e.key === '?') {
      e.preventDefault()
      open = !open
      return
    }
    if (open) return
    const key = e.key.toLowerCase()
    if (key in PAGE_KEYS && Date.now() - gAt < 1500) {
      e.preventDefault()
      gAt = 0
      router.go(PAGE_KEYS[key])
    } else if (key === 'g') gAt = Date.now()
    else if ((key === 'a' || key === 'n') && !e.repeat) press(key === 'a' ? 'approve' : 'next')
    else if (e.key === '/') {
      const find = document.querySelector<HTMLInputElement>('[data-find]')
      if (find) {
        e.preventDefault()
        find.focus()
      }
    }
  }
</script>

<svelte:window {onkeydown} />

<Tip side="right" class="grid" text={compact ? 'Keyboard shortcuts (?)' : undefined}>
  <Button
    variant="ghost"
    size={compact ? 'icon' : 'default'}
    class="text-muted-foreground {compact ? '' : 'justify-start gap-3 px-3'}"
    onclick={() => (open = true)}
    aria-label="Keyboard shortcuts"
    aria-keyshortcuts="?"
  >
    <KeyboardIcon />{#if !compact}Shortcuts{/if}
  </Button>
</Tip>

<Dialog.Root bind:open>
  <Dialog.Content class="sm:max-w-md">
    <Dialog.Header>
      <Dialog.Title>Keyboard shortcuts</Dialog.Title>
      <Dialog.Description>Anywhere but a text field. Two keys are pressed one after the other.</Dialog.Description>
    </Dialog.Header>
    <dl class="space-y-2 text-sm">
      {#each KEYS as [keys, what] (what)}
        <div class="flex items-baseline justify-between gap-4">
          <dt class="flex gap-1">
            {#each keys as key (key)}<Kbd>{key}</Kbd>{/each}
          </dt>
          <dd class="text-muted-foreground">{what}</dd>
        </div>
      {/each}
    </dl>
  </Dialog.Content>
</Dialog.Root>
