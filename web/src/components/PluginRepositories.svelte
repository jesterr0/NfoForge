<script lang="ts">
  // The repositories plugins come from: adding one, which is trusting whoever runs it, and removing one.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Catalog } from '$lib/api'

  let { catalog = $bindable(), may_change }: { catalog: Catalog | null; may_change: boolean } = $props()

  const id = $props.id()
  let url = $state('')
  let token = $state('')
  let error = $state('')
  let said = $state('')
  let busy = $state(false)

  async function act(call: () => Promise<Catalog>, done: string): Promise<boolean> {
    busy = true
    error = said = ''
    try {
      catalog = await call()
      said = done
      return true
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      busy = false
    }
  }

  async function add(e: SubmitEvent) {
    e.preventDefault()
    if (busy) return
    if (await act(() => api.addPluginRepository(url, token), 'Added. Its plugins are under Available.'))
      url = token = ''
  }
</script>

{#if catalog?.repositories.length}
  <ul class="divide-y border-b">
    {#each catalog.repositories as repository (repository.url)}
      <li class="flex flex-wrap items-center gap-3 p-4">
        <div class="min-w-0 flex-1 basis-60 space-y-1">
          <p class="font-medium break-words">{repository.name}</p>
          <p class="font-mono text-xs break-all text-muted-foreground">{repository.url}</p>
          {#if repository.problem}
            <p class="text-sm text-destructive">{repository.problem}</p>
          {:else}
            <p class="text-xs text-muted-foreground">
              {repository.plugins} plugin{repository.plugins === 1 ? '' : 's'}{repository.templates
                ? `, ${repository.templates} NFO template${repository.templates === 1 ? '' : 's'}`
                : ''}{repository.token_set ? ', read with a token' : ''}
            </p>
          {/if}
          {#each repository.left_out as problem, index (index)}
            <p class="text-xs text-warning">Left out: {problem}</p>
          {/each}
        </div>
        <Button
          variant="ghost"
          size="sm"
          disabled={busy || !may_change}
          aria-label="Remove {repository.name}"
          onclick={() => act(() => api.removePluginRepository(repository.url), 'Removed. Its plugins stay installed.')}
        >
          Remove
        </Button>
      </li>
    {/each}
  </ul>
{/if}

<form class="space-y-4 p-4" aria-labelledby="{id}-heading" onsubmit={add}>
  <h3 id="{id}-heading" class="font-medium">Add a repository</h3>
  <p class="text-muted-foreground">
    Its plugins run as NfoForge does, with your files and tracker logins. Add only one whose maker you trust. Nothing is
    installed or updated until you say so.
  </p>
  <div class="space-y-1.5">
    <label for="{id}-url" class="text-sm font-medium">Address of its JSON file</label>
    <Input
      id="{id}-url"
      name="url"
      type="url"
      required
      autocomplete="off"
      autocapitalize="none"
      spellcheck="false"
      placeholder="https://example.com/plugins.json"
      bind:value={url}
    />
  </div>
  <div class="space-y-1.5">
    <label for="{id}-token" class="text-sm font-medium">Token, for a private one (optional)</label>
    <Input
      id="{id}-token"
      name="token"
      type="password"
      autocomplete="off"
      aria-describedby="{id}-token-help"
      bind:value={token}
    />
    <p id="{id}-token-help" class="text-xs text-muted-foreground">
      Kept in the data folder and sent to this address's host only. To change it, add the repository again.
    </p>
  </div>
  <div class="flex flex-wrap items-center gap-3">
    <Button type="submit" disabled={busy || !may_change}>{busy ? 'Reading it…' : 'Add repository'}</Button>
    <p class="text-sm text-muted-foreground" role="status">{said}</p>
    {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
  </div>
</form>
