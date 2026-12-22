<script lang="ts">
  // The tokens there are, to find one and put it where the caret was.
  import { Input } from '$lib/components/ui/input'
  import { api, type TemplateHelper, type Token, type UserToken } from '$lib/api'

  let {
    files = false,
    own = [],
    helpers = [],
    onpick,
    autofocus = false,
  }: {
    /** Only the tokens a file name or title can use. */
    files?: boolean
    /** The profile's user tokens. */
    own?: UserToken[]
    /** What the profile's plugins add to templates. */
    helpers?: TemplateHelper[]
    /** Given the token's name, or for a helper what to write. */
    onpick: (name: string) => void
    autofocus?: boolean
  } = $props()

  const id = $props.id()
  let query = $state('')
  let builtin = $state<Token[]>([])
  let error = $state('')
  $effect(() => {
    api.tokens().then(
      (found) => (builtin = found),
      (err) => (error = err instanceof Error ? err.message : String(err)),
    )
  })

  const words = $derived(query.toLowerCase().split(/\s+/).filter(Boolean))
  // a filter works on what is before it, so it is put in after a token that stands for that
  const added = $derived(
    helpers
      .map((helper) => ({
        ...helper,
        key: `${helper.kind}:${helper.name}`,
        written: `${helper.kind === 'filter' ? 'token | ' : ''}${helper.name}${helper.arguments}`,
        about: `${helper.kind === 'filter' ? 'Plugin filter' : 'Plugin function'}${helper.description ? `: ${helper.description}` : ''}`,
      }))
      .filter((helper) => words.every((word) => `${helper.name} ${helper.about}`.toLowerCase().includes(word))),
  )
  const shown = $derived.by(() => {
    const mine = own.map((token) => ({
      ...token,
      description: `Yours: ${token.description || token.value.split('\n')[0]}`,
    }))
    return [...mine, ...builtin].filter(
      (token) =>
        (!files || token.type === 'FileToken') &&
        words.every((word) => token.name.includes(word) || token.description.toLowerCase().includes(word)),
    )
  })
  const written = (name: string) => (files ? `{${name}}` : `{{ ${name} }}`)
</script>

<div class="flex min-h-0 flex-1 flex-col">
  <div class="border-b p-3">
    <!-- svelte-ignore a11y_autofocus (only in the dialog, where it is the first field) -->
    <Input
      type="search"
      aria-label="Find a token"
      placeholder="Find a token"
      {autofocus}
      aria-describedby="{id}-count"
      bind:value={query}
    />
    <p id="{id}-count" class="sr-only" role="status">{shown.length + added.length} tokens</p>
  </div>
  {#if error}<p class="p-3 text-destructive" role="alert">{error}</p>{/if}
  <ul class="min-h-0 flex-1 overflow-y-auto overscroll-contain p-1.5 [scrollbar-width:thin]">
    {#each added as helper (helper.key)}
      <li>
        <button
          type="button"
          class="w-full rounded-md px-2 py-1.5 text-left hover:bg-accent focus-visible:bg-accent"
          onclick={() => onpick(helper.written)}
        >
          <span class="block font-mono text-xs break-all">{`{{ ${helper.written} }}`}</span>
          <span class="block text-xs text-muted-foreground">{helper.about}</span>
        </button>
      </li>
    {/each}
    {#each shown as token (token.name)}
      <li>
        <button
          type="button"
          class="w-full rounded-md px-2 py-1.5 text-left hover:bg-accent focus-visible:bg-accent"
          onclick={() => onpick(token.name)}
        >
          <span class="block font-mono text-xs break-all">{written(token.name)}</span>
          <span class="block text-xs text-muted-foreground">{token.description}</span>
        </button>
      </li>
    {:else}
      {#if builtin.length && !added.length}<li class="px-2 py-1.5 text-muted-foreground">No token matches.</li>{/if}
    {/each}
  </ul>
</div>
