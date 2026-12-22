<script lang="ts">
  // The text of a template: line numbers, and blocks, tokens and comments in color. A plain textarea does the editing;
  // a copy of its text behind it carries the colors, drawn as highlights so the copy stays one piece of text. Where
  // the browser has no highlights, the textarea shows its own text, uncolored.
  import { tick } from 'svelte'

  let {
    value,
    unknown = [],
    errorLine = null,
    colors,
    label,
    class: height = 'h-[max(24rem,60vh)]',
    onchange,
    onsave,
  }: {
    value: string
    /** Names no token has: underlined. */
    unknown?: string[]
    errorLine?: number | null
    colors: { block: string; variable: string; comment: string; warning: string }
    label: string
    class?: string
    onchange: (value: string) => void
    onsave: () => void
  } = $props()

  let input: HTMLTextAreaElement
  let copy = $state<HTMLElement>()
  let top = $state(0)
  let left = $state(0)
  const lines = $derived(value.split('\n').length)
  const colored = typeof CSS !== 'undefined' && 'highlights' in CSS

  const PARTS = {
    'template-block': /\{%[\s\S]*?%\}/g,
    'template-variable': /\{\{[\s\S]*?\}\}/g,
    'template-comment': /\{#[\s\S]*?#\}/g,
  }

  $effect(() => {
    if (!colored || !copy) return
    const names = unknown
    const text = value
    const node = copy.firstChild
    if (!(node instanceof Text) || node.data.length < text.length) return
    const highlight = (name: string, pattern: RegExp, priority: number) => {
      const ranges = [...text.matchAll(pattern)].map((match) => {
        const range = new Range()
        range.setStart(node, match.index)
        range.setEnd(node, match.index + match[0].length)
        return range
      })
      const made = new Highlight(...ranges)
      made.priority = priority
      CSS.highlights.set(name, made)
    }
    for (const [name, pattern] of Object.entries(PARTS)) highlight(name, pattern, 0)
    // names are identifiers, so there is nothing in them to escape
    if (names.length) highlight('template-unknown', new RegExp(`\\b(?:${names.join('|')})\\b`, 'g'), 1)
    else CSS.highlights.delete('template-unknown')
    return () => {
      for (const name of [...Object.keys(PARTS), 'template-unknown']) CSS.highlights.delete(name)
    }
  })

  /** Put `text` where the caret is, as typing it would: the browser's undo takes it back. */
  export async function insert(text: string) {
    input.focus()
    if (!document.execCommand('insertText', false, text)) {
      input.setRangeText(text, input.selectionStart, input.selectionEnd, 'end')
      onchange(input.value)
    }
    await tick()
  }
</script>

<div
  class={[
    'editor grid grid-cols-[auto_minmax(0,1fr)] overflow-hidden rounded-md border border-input bg-transparent dark:bg-input/30 font-mono text-[13px] leading-5 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50',
    height,
  ]}
  style:--block={colors.block}
  style:--variable={colors.variable}
  style:--comment={colors.comment}
  style:--warn={colors.warning}
>
  <div class="overflow-hidden border-r bg-muted/50 text-right text-muted-foreground select-none" aria-hidden="true">
    <div class="py-2 pr-2 pl-3 tabular-nums" style:transform="translateY({-top}px)">
      {#each { length: lines }, index}
        <div class={errorLine === index + 1 ? 'font-bold text-destructive' : ''}>{index + 1}</div>
      {/each}
    </div>
  </div>
  <div class="relative overflow-hidden">
    {#if colored}
      <pre
        bind:this={copy}
        class="pointer-events-none absolute top-0 left-0 m-0 p-2 font-[inherit] whitespace-pre"
        style:transform="translate({-left}px, {-top}px)"
        aria-hidden="true">{value + '\n'}</pre>
    {/if}
    <textarea
      bind:this={input}
      class={[
        'absolute inset-0 m-0 block size-full resize-none overflow-auto border-0 bg-transparent p-2 font-[inherit] whitespace-pre caret-foreground outline-none',
        colored && 'text-transparent',
      ]}
      wrap="off"
      spellcheck="false"
      autocapitalize="off"
      autocomplete="off"
      aria-label={label}
      {value}
      oninput={(e) => onchange(e.currentTarget.value)}
      onscroll={(e) => {
        top = e.currentTarget.scrollTop
        left = e.currentTarget.scrollLeft
      }}
      onkeydown={(e) => {
        if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 's') {
          // the page's own shortcut saves the settings
          e.preventDefault()
          e.stopPropagation()
          onsave()
        }
      }}></textarea>
  </div>
</div>

<style>
  /* the profile's colors were picked for a light page or a dark one: pulled towards the text to read on both */
  .editor pre::highlight(template-block) {
    color: color-mix(in oklab, var(--block) 70%, var(--foreground));
  }
  .editor pre::highlight(template-variable) {
    color: color-mix(in oklab, var(--variable) 70%, var(--foreground));
  }
  .editor pre::highlight(template-comment) {
    color: color-mix(in oklab, var(--comment) 70%, var(--foreground));
  }
  .editor pre::highlight(template-unknown) {
    color: var(--warn);
    text-decoration: underline wavy var(--warn);
  }
  textarea::selection {
    background: color-mix(in oklab, var(--primary) 35%, transparent);
  }
</style>
