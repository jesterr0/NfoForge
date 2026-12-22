<script lang="ts">
  // `nfoforge trackers`: the profile's trackers in its order, with the code that names each.
  import { api, type Tracker } from '$lib/api'
  import Loader from '../components/Loader.svelte'

  let { name }: { name: string } = $props()

  const credentialClass = (state: string) =>
    state === 'set' ? 'text-success' : state === 'none' ? 'text-muted-foreground' : 'text-warning'

  // two codes to show, ready ones first
  const example = (trackers: Tracker[]) =>
    [...trackers.filter((t) => t.credentials === 'set'), ...trackers]
      .slice(0, 2)
      .map((t) => t.code)
      .join(',')
</script>

<Loader load={() => api.trackers(name)}>
  {#snippet children(trackers)}
    <div class="overflow-x-auto rounded-lg border bg-card">
      <table class="w-full text-left">
        <thead class="border-b text-muted-foreground">
          <tr>
            <th class="px-3 py-2 font-medium">Code</th>
            <th class="px-3 py-2 font-medium">Tracker</th>
            <th class="px-3 py-2 font-medium">Uploads</th>
            <th class="px-3 py-2 font-medium">Credentials</th>
            <th class="px-3 py-2 font-medium">NFO template</th>
          </tr>
        </thead>
        <tbody>
          {#each trackers as tracker (tracker.code)}
            <tr class="border-b last:border-0">
              <td class="px-3 py-2 font-mono">{tracker.code}</td>
              <td class="px-3 py-2">{tracker.name}</td>
              <td class={['px-3 py-2', !tracker.uploads && 'text-muted-foreground']}>
                {tracker.uploads ? 'on' : 'off'}
              </td>
              <td class={['px-3 py-2', credentialClass(tracker.credentials)]}>
                {tracker.credentials}
              </td>
              <td class="px-3 py-2">{tracker.nfo_template || '–'}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p class="mt-3 text-muted-foreground">
      Name them by code on the command line, e.g. <code>--trackers {example(trackers)}</code>.
    </p>
  {/snippet}
</Loader>
