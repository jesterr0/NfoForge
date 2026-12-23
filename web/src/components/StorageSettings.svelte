<script lang="ts">
  // What the working folder takes up, and clearing what is old. What an unfinished release needs is never cleared.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Pile } from '$lib/api'
  import { size } from '$lib/size'
  import Loader from './Loader.svelte'
  import Modal from './Modal.svelte'
  import SettingsCard from './SettingsCard.svelte'

  let { profile }: { profile: string } = $props()

  const id = $props.id()
  let typed = $state<number | null>(30)
  let finished = $state(false)
  let asking = $state(false)
  let busy = $state(false)
  let error = $state('')
  let said = $state('')

  // half a number while it is typed looks like another one
  const days = $derived(typed && Number.isInteger(typed) && typed >= 1 && typed <= 3650 ? typed : 30)
  const some = (pile: Pile) => (pile.count ? `${size(pile.size)} in ${pile.count}` : 'none')

  async function clear(reload: (quiet?: boolean) => void) {
    busy = true
    error = said = ''
    try {
      const done = await api.clearStorage(profile, days, finished)
      said = `Deleted ${size(done.size)}.`
      if (done.problems.length) error = `Not deleted: ${done.problems.join('; ')}`
      reload(true)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = asking = false
    }
  }
</script>

<Loader load={() => api.storage(profile, days)}>
  {#snippet children(found, reload)}
    {const total = $derived(found.old_generated.size + (finished ? found.old_finished.size : 0))}
    {const count = $derived(found.old_generated.count + (finished ? found.old_finished.count : 0))}
    <SettingsCard title="Storage" note="What this profile's working folder holds: {found.folder}">
      <div class="space-y-4">
        <div class="overflow-x-auto">
          <table class="w-full text-left">
            <thead class="text-xs text-muted-foreground">
              <tr class="border-b">
                <th scope="col" class="py-1.5 pr-4 font-medium">What</th>
                <th scope="col" class="py-1.5 pr-4 font-medium">All</th>
                <th scope="col" class="py-1.5 font-medium">Older than {days} days</th>
              </tr>
            </thead>
            <tbody class="tabular-nums">
              <tr class="border-b">
                <th scope="row" class="py-2 pr-4 font-normal">Screenshots, torrents and NFOs</th>
                <td class="py-2 pr-4">{some(found.generated)}</td>
                <td class="py-2">{some(found.old_generated)}</td>
              </tr>
              <tr>
                <th scope="row" class="py-2 pr-4 font-normal">Finished releases</th>
                <td class="py-2 pr-4">{some(found.finished)}</td>
                <td class="py-2">{some(found.old_finished)}</td>
              </tr>
            </tbody>
          </table>
        </div>
        {#if found.in_use}
          <p class="text-sm text-muted-foreground">
            {found.in_use} older {found.in_use === 1 ? 'one is' : 'ones are'} kept: a release that is not finished needs {found.in_use ===
            1
              ? 'it'
              : 'them'}.
          </p>
        {/if}
        <div class="flex items-center gap-2">
          <label for="{id}-days">Clear what has not changed for</label>
          <Input id="{id}-days" type="number" min="1" max="3650" class="w-24" bind:value={typed} />
          <span>days</span>
        </div>
        <div>
          <label class="flex items-center gap-2">
            <input type="checkbox" class="size-4 accent-primary" bind:checked={finished} />Finished releases too
          </label>
          <p class="mt-1 pl-6 text-xs text-muted-foreground">
            They leave the Releases page, and can't be sent to more trackers any more.
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <Button variant="outline" disabled={busy || !count} onclick={() => (asking = true)}>
            {count ? `Clear ${size(total)}…` : 'Nothing to clear'}
          </Button>
          <p class="text-sm text-muted-foreground" role="status">{said}</p>
          {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
        </div>
      </div>
    </SettingsCard>
    {#if asking}
      <Modal title="Clear {size(total)}?" onclose={() => (asking = false)}>
        <div class="space-y-4 p-4">
          <p>
            Screenshots, torrents and NFOs{finished ? ', and finished releases,' : ''} that have not changed for {days} days
            are deleted. Your media files stay.
          </p>
          <div class="flex justify-end gap-2">
            <!-- svelte-ignore a11y_autofocus (the safe button of a dialog) -->
            <Button variant="outline" autofocus onclick={() => (asking = false)}>Keep them</Button>
            <Button variant="destructive" disabled={busy} onclick={() => clear(reload)}>
              {busy ? 'Deleting…' : 'Delete'}
            </Button>
          </div>
        </div>
      </Modal>
    {/if}
  {/snippet}
</Loader>
