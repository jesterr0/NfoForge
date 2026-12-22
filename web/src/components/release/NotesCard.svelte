<script lang="ts">
  // The release's own text: its notes, picked from the kept ones or written here, and what the NFO templates ask for.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api } from '$lib/api'
  import { selectClass, textClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import PartCard from './PartCard.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.notes)
  const saved = $derived(release.options?.notes ?? {})
  const sent = $derived(release.request.release_notes ?? at.details.release_notes ?? '')
  // what is being typed; null shows what the draft has
  let typed = $state<string | null>(null)
  const text = $derived(typed ?? sent)
  const same = (a: string, b: string) => a.replaceAll('\r\n', '\n') === b.replaceAll('\r\n', '\n')
  const kept = $derived(Object.keys(saved).find((name) => text && same(saved[name], text)))
  const prompts = $derived(Object.entries(at.details.prompt_tokens ?? {}))

  const sentLogs = $derived(release.request.encode_logs ?? at.details.encode_logs ?? '')
  let typedLogs = $state<string | null>(null)
  const logs = $derived(typedLogs ?? sentLogs)

  function typeLogs(value: string | null) {
    typedLogs = value
    release.typing.logs = value !== null
  }

  // an empty box is a decision too: a plugin may have filled it in
  async function sendLogs(value: string) {
    const taken = await release.change({ encode_logs: value.trim() ? value : '' })
    if (taken && typedLogs === value) typeLogs(null)
  }

  let name = $state('')
  let busy = $state(false)
  let error = $state('')

  function type(value: string | null) {
    typed = value
    release.typing.notes = value !== null
  }

  async function send(value: string) {
    const taken = await release.change({ release_notes: value.trim() ? value : null })
    // typed on meanwhile: leave that
    if (taken && typed === value) type(null)
  }

  async function keep(note: string, value: string | null) {
    busy = true
    error = ''
    try {
      const { notes } = await (value === null
        ? api.deleteNote(release.profile, note)
        : api.saveNote(release.profile, note, value))
      if (release.options) release.options = { ...release.options, notes }
      name = ''
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  const summary = $derived(kept ?? (sent.trim() ? sent.trim().split('\n')[0] : 'No release notes'))
</script>

<PartCard title="Notes" states={[at.state]} {summary}>
  <PartProblem {release} part="notes" />

  <div class="space-y-2">
    <div class="flex flex-wrap items-end justify-between gap-2">
      <label for="notes-text" class="font-medium">Release notes</label>
      {#if Object.keys(saved).length}
        <select
          class={[selectClass, 'max-w-60']}
          aria-label="Use kept notes"
          value={kept ?? ''}
          onchange={(e) => {
            const note = saved[e.currentTarget.value]
            if (note === undefined) return
            type(note)
            void send(note)
          }}
        >
          <option value="" disabled>Use kept notes…</option>
          {#each Object.keys(saved) as note (note)}<option value={note}>{note}</option>{/each}
        </select>
      {/if}
    </div>
    <textarea
      id="notes-text"
      class={[textClass, 'max-h-96 min-h-24 text-sm']}
      rows="4"
      aria-describedby="notes-help"
      value={text}
      oninput={(e) => type(e.currentTarget.value)}
      onchange={(e) => void send(e.currentTarget.value)}></textarea>
    <p id="notes-help" class="text-xs text-muted-foreground">
      They go where the NFO template has <code class="font-mono">{'{{ release_notes }}'}</code>.
    </p>
    {#if text.trim()}
      {#if kept}
        <div class="flex items-center gap-2 text-sm text-muted-foreground">
          Kept as “{kept}”.
          <Button variant="ghost" size="sm" disabled={busy} onclick={() => keep(kept!, null)}>Stop keeping it</Button>
        </div>
      {:else}
        <form
          class="flex max-w-md gap-2"
          onsubmit={(e) => {
            e.preventDefault()
            void keep(name, text)
          }}
        >
          <Input aria-label="Name to keep these notes under" placeholder="Name" list="notes-names" bind:value={name} />
          <datalist id="notes-names">
            {#each Object.keys(saved) as note (note)}<option value={note}></option>{/each}
          </datalist>
          <Button type="submit" variant="outline" disabled={busy || !name.trim()}>
            {name.trim() in saved ? 'Replace' : 'Keep for reuse'}
          </Button>
        </form>
      {/if}
    {/if}
    {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
  </div>

  <div class="space-y-2">
    <label for="notes-logs" class="font-medium">Encode logs</label>
    <textarea
      id="notes-logs"
      class={[textClass, 'max-h-96 min-h-16 text-xs']}
      rows="2"
      spellcheck="false"
      aria-describedby="logs-help"
      value={logs}
      oninput={(e) => typeLogs(e.currentTarget.value)}
      onchange={(e) => void sendLogs(e.currentTarget.value)}></textarea>
    <p id="logs-help" class="text-xs text-muted-foreground">
      They go where the NFO template has <code class="font-mono">{'{{ encode_logs }}'}</code>.
    </p>
  </div>

  {#if prompts.length}
    <fieldset class="grid gap-3 sm:grid-cols-2">
      <legend class="mb-2 font-medium">Asked for by the NFO templates</legend>
      {#each prompts as [token, value] (token)}
        <div class="space-y-1">
          <label for="prompt-{token}" class="text-sm">{token.replace(/^prompt_/, '').replaceAll('_', ' ')}</label>
          <Input
            id="prompt-{token}"
            {value}
            onchange={(e) => {
              const given = e.currentTarget.value
              void release.change((request) => ({ prompt_tokens: { ...request.prompt_tokens, [token]: given } }))
            }}
          />
        </div>
      {/each}
    </fieldset>
  {/if}
</PartCard>
