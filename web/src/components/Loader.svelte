<script lang="ts" generics="T">
  // Loads `load()` again whenever it changes (a new profile), showing loading and errors the same way on every page.
  import type { Snippet } from 'svelte'

  let { load, children }: { load: () => Promise<T>; children: Snippet<[T, (quiet?: boolean) => void]> } = $props()

  let data = $state<T | null>(null)
  let error = $state('')
  let loading = $state(true)
  let run = 0

  // quiet: a look at whether anything changed, which should not dim the page each time
  async function fetchData(source: () => Promise<T>, quiet = false) {
    const mine = ++run
    loading = !quiet
    error = ''
    try {
      const value = await source()
      if (mine === run) data = value
    } catch (err) {
      // a look that failed leaves what is shown; the next one may go better
      if (mine === run && !(quiet && data !== null)) {
        data = null
        error = err instanceof Error ? err.message : String(err)
      }
    } finally {
      if (mine === run) loading = false
    }
  }

  $effect(() => {
    fetchData(load)
  })
</script>

{#if error}
  <p class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">{error}</p>
{:else if data !== null}
  <div class={{ 'opacity-60': loading }}>{@render children(data, (quiet) => fetchData(load, quiet))}</div>
{:else if loading}
  <p class="text-muted-foreground" role="status">Loading…</p>
{/if}
