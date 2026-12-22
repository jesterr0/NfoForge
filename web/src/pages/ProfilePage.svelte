<script lang="ts">
  // `config path` and `config check`: where NfoForge keeps its files, and every reason this profile could not upload.
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import CircleCheckIcon from '@lucide/svelte/icons/circle-check'
  import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Profiles } from '$lib/api'
  import Loader from '../components/Loader.svelte'

  let { name, info }: { name: string; info: Profiles } = $props()

  let trackersInput = $state('')
  let trackers = $state('')

  const labels: Record<keyof Profiles['paths'], string> = {
    data_folder: 'Data folder',
    profiles: 'Profiles',
    templates: 'Templates',
    plugins: 'Plugins',
    logs: 'Logs',
  }

  function checkTrackers(e: SubmitEvent) {
    e.preventDefault()
    trackers = trackersInput.trim()
  }
</script>

<div class="space-y-6">
  <Card.Root>
    <Card.Header>
      <Card.Title>Check {name}</Card.Title>
      <Card.Description>
        Every reason this profile could not upload, at once. Without trackers named, it checks the ones with credentials
        or in a preset.
      </Card.Description>
    </Card.Header>
    <Card.Content class="space-y-4">
      <form class="flex gap-2" onsubmit={checkTrackers}>
        <label for="check-trackers" class="sr-only">Trackers to check</label>
        <Input
          id="check-trackers"
          placeholder="Tracker codes, e.g. TL,BHD"
          class="max-w-xs"
          bind:value={trackersInput}
        />
        <Button type="submit" variant="secondary">Check</Button>
      </form>
      <Loader load={() => api.check(name, trackers || undefined)}>
        {#snippet children(check)}
          <p class="font-mono break-all text-muted-foreground">{check.path}</p>
          {#if check.trackers_checked.length}
            <p class="text-muted-foreground">Trackers checked: {check.trackers_checked.join(', ')}</p>
          {/if}
          {#if check.unknown_trackers.length}
            <p class="text-destructive">Not a tracker: {check.unknown_trackers.join(', ')}</p>
          {/if}
          {#if check.findings.length}
            <ul class="mt-3 space-y-2">
              {#each check.findings as finding, i (i)}
                <li class="flex gap-2">
                  {#if finding.severity === 'problem'}
                    <CircleAlertIcon class="mt-0.5 size-4 shrink-0 text-destructive" aria-label="Problem" />
                  {:else}
                    <TriangleAlertIcon class="mt-0.5 size-4 shrink-0 text-warning" aria-label="Warning" />
                  {/if}
                  <span><span class="font-medium">{finding.subject}:</span> {finding.message}</span>
                </li>
              {/each}
            </ul>
            <p class="mt-3 text-muted-foreground">{check.problems} problem(s), {check.warnings} warning(s).</p>
          {:else}
            <p class="mt-3 flex items-center gap-2 text-success">
              <CircleCheckIcon class="size-4" /> No problems found.
            </p>
          {/if}
        {/snippet}
      </Loader>
    </Card.Content>
  </Card.Root>

  <Card.Root>
    <Card.Header>
      <Card.Title>Where NfoForge keeps its files</Card.Title>
      <Card.Description>On the server. Edit a profile with <code>nfoforge config edit</code> for now.</Card.Description>
    </Card.Header>
    <Card.Content>
      {#if info.problems.length}
        <p class="mb-3 text-destructive" role="alert">{info.problems.join('; ')}</p>
      {/if}
      <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        {#each Object.entries(labels) as [key, label] (key)}
          <dt class="text-muted-foreground">{label}</dt>
          <dd class="font-mono break-all">{info.paths[key as keyof Profiles['paths']]}</dd>
        {/each}
      </dl>
    </Card.Content>
  </Card.Root>
</div>
