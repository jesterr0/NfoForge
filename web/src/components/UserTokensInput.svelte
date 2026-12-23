<script lang="ts">
  // The user's own tokens: text they reuse in names and NFO templates.
  import PlusIcon from '@lucide/svelte/icons/plus'
  import TrashIcon from '@lucide/svelte/icons/trash-2'
  import { tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { UserToken } from '$lib/api'

  let { value, onchange }: { value: UserToken[]; onchange: (value: UserToken[]) => void } = $props()

  const id = $props.id()
  let list: HTMLUListElement
  const PREFIX = 'usr_'

  const put = (index: number, change: Partial<UserToken>) =>
    onchange(value.map((old, i) => (i === index ? { ...old, ...change } : old)))
  // what a name may have, so a space typed becomes the underscore it would have to be
  const tidy = (name: string) =>
    PREFIX +
    name
      .toLowerCase()
      .replace(/[\s-]+/g, '_')
      .replace(/[^a-z_]/g, '')

  async function add() {
    onchange([...value, { name: PREFIX, value: '', type: 'NfoToken', description: '' }])
    await tick()
    list.lastElementChild?.querySelector('input')?.focus()
  }
</script>

<ul bind:this={list} class="space-y-3">
  {#each value as token, index (index)}
    {const name = $derived(token.name.startsWith(PREFIX) ? token.name.slice(PREFIX.length) : token.name)}
    <li class="space-y-3 rounded-md border bg-background/50 p-3">
      <div class="flex flex-wrap items-end gap-3">
        <div class="min-w-48 flex-1 space-y-1.5">
          <label for="{id}-name-{index}" class="text-sm text-muted-foreground">Name</label>
          <div class="flex items-center gap-1">
            <span class="font-mono text-muted-foreground" aria-hidden="true">{PREFIX}</span>
            <Input
              id="{id}-name-{index}"
              class="font-mono"
              placeholder="signature"
              spellcheck="false"
              aria-describedby="{id}-use-{index}"
              value={name}
              oninput={(e) => {
                const typed = tidy(e.currentTarget.value)
                e.currentTarget.value = typed.slice(PREFIX.length)
                put(index, { name: typed })
              }}
            />
          </div>
        </div>
        <div class="min-w-48 flex-1 space-y-1.5">
          <label for="{id}-type-{index}" class="text-sm text-muted-foreground">Used in</label>
          <select
            id="{id}-type-{index}"
            class="block w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
            value={token.type}
            onchange={(e) => put(index, { type: e.currentTarget.value as UserToken['type'] })}
          >
            <option value="NfoToken">NFOs only (any number of lines)</option>
            <option value="FileToken">File names, titles and NFOs (one line)</option>
          </select>
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Remove {name ? token.name : 'this token'}"
          onclick={() => onchange(value.filter((_, i) => i !== index))}
        >
          <TrashIcon />
        </Button>
      </div>
      <div class="space-y-1.5">
        <label for="{id}-value-{index}" class="text-sm text-muted-foreground">Text it stands for</label>
        <textarea
          id="{id}-value-{index}"
          class={[
            'field-sizing-content block max-h-80 w-full resize-y rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5 font-mono text-sm',
            token.type === 'NfoToken' ? 'min-h-20' : 'min-h-9',
          ]}
          rows={token.type === 'NfoToken' ? 3 : 1}
          spellcheck="false"
          value={token.value}
          oninput={(e) => put(index, { value: e.currentTarget.value })}></textarea>
      </div>
      <div class="space-y-1.5">
        <label for="{id}-about-{index}" class="text-sm text-muted-foreground">What it is for (optional)</label>
        <Input
          id="{id}-about-{index}"
          placeholder="Shown where tokens are listed"
          value={token.description}
          oninput={(e) => put(index, { description: e.currentTarget.value })}
        />
      </div>
      {#if name}
        <p id="{id}-use-{index}" class="text-xs text-muted-foreground">
          Write <code class="font-mono">{`{{ ${token.name} }}`}</code> in a template{#if token.type === 'FileToken'}, or
            <code class="font-mono">{`{${token.name}}`}</code> in a file name or title{/if}.
        </p>
      {/if}
    </li>
  {:else}
    <li class="text-muted-foreground">None yet. A signature or a group's rules, say, kept in one place.</li>
  {/each}
</ul>
<Button class="mt-3" variant="outline" size="sm" onclick={add}><PlusIcon />Add a token</Button>
