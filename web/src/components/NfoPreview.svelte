<script lang="ts">
  // An NFO about as its tracker's page will show it: its BBCode drawn, with the release's own screenshots where their
  // links will be. Made of elements, never of HTML: an NFO can hold anything.
  import { colorOf, hasMarkup, readMarkup, sizeOf, textOf, webAddress, type Markup } from '$lib/bbcode'

  let {
    text,
    label,
    pictures = {},
  }: {
    text: string
    label: string
    /** The pictures that are not uploaded yet, by what their stand-in link calls them: a number from 1, or a graph. */
    pictures?: Record<string, string>
  } = $props()

  const tree = $derived(readMarkup(text))
  const plain = $derived(!hasMarkup(tree))

  /** Where a link goes: a stand-in's to the picture here. */
  function address(given: string): string | null {
    const url = webAddress(given)
    const name = url && /^https:\/\/nfoforge\.invalid\/(\d+|[a-z][a-z0-9_]*)(?:\.thumb)?\.png$/.exec(url)?.[1]
    return name ? (pictures[name] ?? null) : url
  }
  const SIDES: Record<string, string> = { center: 'center', left: 'left', right: 'right' }
  const BOLD: Record<string, string> = { h1: 'text-lg', h2: 'text-base', h3: 'text-sm' }
</script>

{#snippet picture(given: string)}
  {const url = $derived(address(given))}
  {#if url}<img
      src={url}
      alt="In the NFO"
      referrerpolicy="no-referrer"
      loading="lazy"
      class="inline-block max-h-64 max-w-full align-bottom"
    />{:else}<span class="opacity-70">[picture: {given.trim()}]</span>{/if}
{/snippet}

{#snippet draw(items: Markup[])}
  {#each items as item, i (i)}
    {#if typeof item === 'string'}{item}
    {:else if item.tag === 'b'}<strong>{@render draw(item.children)}</strong>
    {:else if item.tag === 'i'}<em>{@render draw(item.children)}</em>
    {:else if item.tag === 'u'}<u>{@render draw(item.children)}</u>
    {:else if item.tag === 's'}<s>{@render draw(item.children)}</s>
    {:else if item.tag in SIDES || item.tag === 'align'}
      <div style:text-align={SIDES[item.tag] ?? SIDES[item.arg.toLowerCase()]}>{@render draw(item.children)}</div>
    {:else if item.tag === 'color'}<span style:color={colorOf(item.arg)}>{@render draw(item.children)}</span>
    {:else if item.tag === 'size'}<span style:font-size={sizeOf(item.arg)}>{@render draw(item.children)}</span>
    {:else if item.tag in BOLD}<div class={['font-semibold', BOLD[item.tag]]}>{@render draw(item.children)}</div>
    {:else if item.tag === 'url'}
      {const url = $derived(address(item.arg || textOf(item.children)))}
      {#if url}<a class="text-[#7cb7ff] hover:underline" href={url} target="_blank" rel="noopener noreferrer">
          {@render draw(item.children)}
        </a>{:else}{@render draw(item.children)}{/if}
    {:else if item.tag === 'img'}{@render picture(textOf(item.children))}
    {:else if item.tag === 'comparison'}
      <div class="rounded border border-white/20 p-2">
        <p class="font-semibold">Comparison: {item.arg}</p>
        {#each textOf(item.children)
          .split(/[\s,]+/)
          .filter(Boolean) as given, n (n)}{@render picture(given)}{' '}{/each}
      </div>
    {:else if ['code', 'pre', 'mediainfo'].includes(item.tag)}
      <div class="my-1 rounded bg-black/30 p-2">{textOf(item.children).replace(/^\n|\n$/g, '')}</div>
    {:else if ['quote', 'note', 'alert'].includes(item.tag)}
      <div class="my-1 border-l-2 border-white/30 pl-3">
        {#if item.arg}<p class="font-semibold">{item.arg}</p>{/if}{@render draw(item.children)}
      </div>
    {:else if item.tag === 'spoiler' || item.tag === 'hide'}
      <details class="my-1 rounded border border-white/20 p-2">
        <summary class="cursor-pointer">{item.arg || 'Spoiler'}</summary>{@render draw(item.children)}
      </details>
    {:else if item.tag === 'list'}
      <ul class="ml-5 list-disc whitespace-normal">
        {#each item.children.filter((child) => typeof child !== 'string') as child, n (n)}
          <li class="whitespace-pre-wrap">{@render draw(typeof child === 'string' ? [child] : child.children)}</li>
        {/each}
      </ul>
    {:else if item.tag === 'table'}
      <div class="overflow-x-auto whitespace-normal">
        <table class="border-collapse">
          <tbody>
            {#each item.children as row, n (n)}
              {#if typeof row !== 'string' && row.tag === 'tr'}
                <tr>
                  {#each row.children as cell, c (c)}
                    {#if typeof cell !== 'string'}
                      <td class={['border border-white/20 px-2 py-1 align-top', cell.tag === 'th' && 'font-semibold']}>
                        {@render draw(cell.children)}
                      </td>
                    {/if}
                  {/each}
                </tr>
              {/if}
            {/each}
          </tbody>
        </table>
      </div>
    {:else}{@render draw(item.children)}{/if}
  {/each}
{/snippet}

<div class="space-y-1.5">
  <!-- dark in either theme, as nearly every tracker is: its colors are picked for that -->
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (it can scroll, so the keyboard has to reach it) -->
  <div
    role="region"
    aria-label={label}
    tabindex="0"
    class="max-h-[32rem] min-h-40 overflow-auto rounded-md border bg-[#1c1c20] p-3 font-mono text-xs wrap-anywhere whitespace-pre-wrap text-[#e7e5e4]"
  >
    {#if plain}{text}{:else}{@render draw(tree)}{/if}
  </div>
  <p class="text-xs text-muted-foreground">
    {plain
      ? 'It has no BBCode, so this is its text as it is.'
      : 'About how it will look. Each site draws it a little differently.'}
  </p>
</div>
