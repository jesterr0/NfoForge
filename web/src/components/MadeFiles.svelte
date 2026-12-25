<script lang="ts">
  // What a finished release made, to take along: each tracker's torrent, NFO and title, and the MediaInfo. For whoever
  // uploads by hand, or wants a torrent again.
  import CheckIcon from '@lucide/svelte/icons/check'
  import DownloadIcon from '@lucide/svelte/icons/download'
  import { Button } from '$lib/components/ui/button'
  import { api, type ReleaseFiles } from '$lib/api'
  import CopyButton from './CopyButton.svelte'

  let {
    profile,
    id,
    onchange,
  }: {
    profile: string
    id: string
    /** Called once it was said to be uploaded somewhere, or that was taken back. */
    onchange?: () => void
  } = $props()

  let files = $state.raw<ReleaseFiles | null>(null)
  let error = $state('')
  $effect(() => {
    let current = true
    files = null
    error = ''
    api.releaseFiles(profile, id).then(
      (found) => current && (files = found),
      (err) => current && (error = err instanceof Error ? err.message : String(err)),
    )
    return () => (current = false)
  })

  let saving = $state(false)
  async function mark(tracker: string, uploaded: boolean) {
    saving = true
    error = ''
    try {
      files = await api.uploadedByHand(profile, id, tracker, uploaded)
      onchange?.()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      saving = false
    }
  }

  const titles: Record<string, HTMLElement> = $state({})
  const nfos: Record<string, HTMLElement> = $state({})
  let mediainfo = $state<HTMLElement>()
  /** The text to select has to be in view. */
  const opened = (element?: HTMLElement) => {
    const fold = element?.closest('details')
    if (fold) fold.open = true
    return element
  }
  const link = (tracker: string, kind: string) => api.releaseFile(profile, id, `${tracker}/${kind}`)
</script>

{#if error}<p class="text-destructive wrap-anywhere" role="alert">{error}</p>{/if}
{#if files?.trackers.length}
  <section class="space-y-3" aria-label="Files">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 class="font-medium">Files</h2>
      <Button size="sm" variant="outline" href={api.releaseFile(profile, id, 'all.zip')} download>
        <DownloadIcon />Download all
      </Button>
    </div>
    <ul class="well divide-y rounded-md border">
      {#each files.trackers as one (one.name)}
        <li class="space-y-2 p-3">
          <p class="font-medium">
            {one.label}
            <span class="text-xs font-normal text-muted-foreground">
              {one.by_hand ? 'uploaded by hand' : one.uploaded ? 'uploaded' : 'not uploaded'}
            </span>
          </p>
          {#if one.title}
            <p bind:this={titles[one.name]} class="font-mono text-sm wrap-anywhere">{one.title}</p>
          {/if}
          <div class="flex flex-wrap items-center gap-2">
            {#if one.torrent}
              <Button
                size="sm"
                variant="outline"
                href={link(one.name, 'torrent')}
                download
                aria-label="Torrent for {one.label}"
              >
                <DownloadIcon />Torrent
              </Button>
            {:else}
              <span class="text-sm text-muted-foreground">Its torrent was cleaned up.</span>
            {/if}
            {#if one.nfo}
              <Button
                size="sm"
                variant="outline"
                href={link(one.name, 'nfo')}
                download
                aria-label="NFO for {one.label}"
              >
                <DownloadIcon />NFO
              </Button>
              <CopyButton text={one.nfo} label="Copy NFO" of={one.label} shown={() => opened(nfos[one.name])} />
            {/if}
            {#if one.title}
              <CopyButton text={one.title} label="Copy title" of={one.label} shown={() => titles[one.name]} />
            {/if}
            {#if one.by_hand || !one.uploaded}
              <Button
                size="sm"
                variant={one.by_hand ? 'ghost' : 'outline'}
                class="sm:ml-auto"
                disabled={saving}
                title={one.by_hand
                  ? 'It is not there after all'
                  : 'For when you uploaded it yourself. NfoForge does not send it there again.'}
                aria-label={one.by_hand ? `Undo: it is not on ${one.label}` : `I uploaded it to ${one.label}`}
                onclick={() => void mark(one.name, !one.by_hand)}
              >
                {#if one.by_hand}Undo{:else}<CheckIcon />I uploaded it{/if}
              </Button>
            {/if}
          </div>
          {#if one.nfo}
            <details>
              <summary class="w-fit cursor-pointer text-sm text-muted-foreground">Show the NFO</summary>
              <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls) -->
              <pre
                bind:this={nfos[one.name]}
                tabindex="0"
                role="region"
                aria-label="NFO of {one.label}"
                class="mt-2 max-h-96 overflow-auto rounded-md border bg-background p-3 text-xs">{one.nfo}</pre>
            </details>
          {/if}
        </li>
      {/each}
    </ul>
    {#if files.mediainfo}
      <div class="space-y-2">
        <CopyButton text={files.mediainfo} label="Copy MediaInfo" of="the release" shown={() => opened(mediainfo)} />
        <details>
          <summary class="w-fit cursor-pointer text-sm text-muted-foreground">Show the MediaInfo</summary>
          <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls) -->
          <pre
            bind:this={mediainfo}
            tabindex="0"
            role="region"
            aria-label="MediaInfo"
            class="mt-2 max-h-96 overflow-auto rounded-md border bg-background p-3 text-xs">{files.mediainfo}</pre>
        </details>
      </div>
    {/if}
  </section>
{/if}
