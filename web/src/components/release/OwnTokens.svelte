<script lang="ts">
  // For this release only: values that tokens have whatever the files say, and another file name template.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Token } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import PairsInput from '../PairsInput.svelte'
  import Fold from './Fold.svelte'

  let {
    release,
    renamed,
  }: {
    release: Release
    /** The files get new names, which a template can be given for. */
    renamed: boolean
  } = $props()

  const id = $props.id()
  const sent = $derived({
    token: release.request.filename_token ?? '',
    pairs: release.request.token_overrides,
  })
  // what is being typed; null shows what the draft has
  let typed = $state<{ token: string; pairs: Record<string, string> } | null>(null)
  const shown = $derived(typed ?? sent)
  const count = $derived(Object.keys(sent.pairs).length)
  // the list is made anew when it goes back to what the draft has
  let turn = $state(0)
  let known = $state<Token[]>([])
  const unknown = $derived(
    known.length ? Object.keys(shown.pairs).filter((name) => !known.some((token) => token.name === name)) : [],
  )

  $effect(() => {
    api.tokens().then(
      (tokens) => (known = tokens),
      () => {},
    )
  })

  function type(change: Partial<typeof sent>) {
    typed = { ...$state.snapshot(shown), ...change }
    release.typing.tokens = true
  }

  function settle() {
    typed = null
    release.typing.tokens = false
    turn++
  }

  async function send(token: string, pairs: Record<string, string>) {
    const before = typed
    const taken = await release.change({ filename_token: token.trim() || null, token_overrides: pairs })
    // typed on meanwhile: leave that
    if (taken && typed === before) settle()
  }
</script>

<Fold
  title="Tokens for this release"
  summary={[count && `${count} value${count === 1 ? '' : 's'} set`, sent.token && 'its own file name template']
    .filter(Boolean)
    .join(' · ') || "The profile's"}
  given={count > 0 || Boolean(sent.token)}
>
  <form
    class="space-y-4"
    onsubmit={(e) => {
      e.preventDefault()
      void send(shown.token, $state.snapshot(shown.pairs))
    }}
  >
    {#key turn}
      <PairsInput
        label="Token values"
        help="Used in this release's names and titles whatever its files say. Leave a value empty to leave the token out."
        names="edition"
        offered={known}
        bind:value={() => shown.pairs, (pairs) => type({ pairs })}
      />
    {/key}
    {#if unknown.length}
      <p class="text-sm text-warning">Not a token, so it does nothing: {unknown.join(', ')}</p>
    {/if}
    {#if renamed}<div class="space-y-1.5">
        <label for="{id}-token" class="text-sm font-medium">File name template</label>
        <Input
          id="{id}-token"
          class="font-mono"
          spellcheck="false"
          placeholder="The profile's"
          bind:value={() => shown.token, (token) => type({ token })}
        />
      </div>{/if}
    <div class="flex flex-wrap gap-2">
      <Button type="submit" size="sm" disabled={!typed || release.saving > 0}>Use these</Button>
      {#if typed}
        <Button size="sm" variant="ghost" onclick={settle}>Undo typing</Button>
      {/if}
      {#if count || sent.token}
        <Button size="sm" variant="outline" disabled={release.saving > 0} onclick={() => void send('', {})}>
          Back to the profile's
        </Button>
      {/if}
    </div>
  </form>
</Fold>
