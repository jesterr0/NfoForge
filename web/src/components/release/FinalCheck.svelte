<script lang="ts">
  // The last look before a release goes out, and the only way it does: what each tracker is about to get, a tab for each,
  // with what the upload says of itself there to change. Nothing leaves until the button at the bottom is pressed.
  import CheckIcon from '@lucide/svelte/icons/check'
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftReviewed } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import DupeList from '../DupeList.svelte'
  import Modal from '../Modal.svelte'
  import RenameList from '../RenameList.svelte'
  import ShotStrip from '../ShotStrip.svelte'
  import Tabs from '../Tabs.svelte'
  import NfoEditor from './NfoEditor.svelte'
  import TrackerOptions from './TrackerOptions.svelte'

  let {
    release,
    approving = false,
    page,
    onclose,
    ondone,
  }: {
    release: Release
    /** It is approved, to go out later, instead of uploaded. */
    approving?: boolean
    /** The release's own page, where there is a way to it. */
    page?: string
    onclose: () => void
    /** It is on its way, or approved. */
    ondone: () => void
  } = $props()

  const uid = $props.id()
  const review = $derived(release.parts.review.details)
  const rows = $derived(release.reviewed)
  let picked = $state('')
  const open = $derived(rows.find((row) => row.name === picked)?.name ?? release.going[0]?.name ?? rows[0]?.name ?? '')
  const item = $derived(rows.find((row) => row.name === open))

  const sent = $derived(release.going.filter((row) => release.uploads(row.name)).length)
  const left = $derived(rows.filter((row) => !release.going.includes(row)))
  const renames = $derived(review.renames ?? [])
  const clients = $derived(release.options?.clients ?? [])
  /** It goes without screenshots though there are some, and nobody chose that. */
  const hostless = (row: DraftReviewed) => release.homeless.some((one) => one.name === row.name)
  const many = (n: number) => `${n} ${n === 1 ? 'tracker' : 'trackers'}`

  const shots = $derived.by(() => {
    const { images = [], links = [], made = 0 } = release.parts.screenshots.details
    return images.length
      ? images.map((name) => ({ name, url: api.draftFile(release.profile, release.id, 'picked', name, made) }))
      : links.map((link, i) => ({ name: `Screenshot ${i + 1}`, ...link }))
  })

  // what was just changed is waited for, so this is off only when there is nothing to send
  let busy = $state(false)
  const can = $derived(release.view.ready && release.going.length > 0 && !release.view.queued && !busy)

  async function go() {
    busy = true
    try {
      if (!(await release.settle())) return
      if (await (approving ? release.approve() : release.upload())) ondone()
    } finally {
      busy = false
    }
  }
</script>

<Modal
  title={approving ? 'Check before you approve' : 'Check before upload'}
  class="w-[min(72rem,calc(100vw-2rem))]"
  {onclose}
>
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so the keyboard has to reach it) -->
  <div class="min-h-0 space-y-4 overflow-y-auto p-4" role="region" aria-label="What goes out" tabindex="0">
    {#if renames.length}
      <div class="well rounded-md border p-3 text-sm">
        <p id="{uid}-renames" class="mb-2 font-medium">Renamed when you upload</p>
        <RenameList {renames} labelledby="{uid}-renames" />
      </div>
    {:else if release.outputNames.length}
      <p class="font-mono text-sm wrap-anywhere">
        {release.outputNames[0]}{#if release.outputNames.length > 1}<span class="font-sans text-muted-foreground">
            and {release.outputNames.length - 1} more
          </span>{/if}
      </p>
    {/if}
    {#if sent && clients.length}
      <p class="text-sm text-muted-foreground wrap-anywhere">
        {release.request.no_inject ? 'Not added to' : 'Added to'}
        {clients.join(', ')}{#if !release.request.no_inject && review.save_path?.path}, where the release is in
          <span class="font-mono">{review.save_path.path}</span>{/if}.
      </p>
    {/if}

    {#if rows.length}
      <div>
        <Tabs items={rows} bind:value={() => open, (name) => (picked = name)} label="Trackers" prefix="{uid}-tab">
          {#snippet tab(row)}
            {const goes = $derived(release.selected(row))}
            <span class={['font-medium', !goes && 'line-through']}>{row.label}</span>
            {#if !goes}<span class="ml-1 text-xs">left out</span>
            {:else if !release.uploads(row.name)}<span class="ml-1 text-xs">files only</span>
            {:else}
              {#each release.said(row.name).picked as word (word)}
                {' '}<span class="ml-1 rounded-full bg-muted px-2 py-0.5 text-xs text-foreground">{word}</span>
              {/each}
            {/if}
            {#if row.problem || row.outdated || hostless(row)}
              <CircleAlertIcon class="ml-1 inline size-4 text-warning" aria-label="Something to look at" />
            {/if}
          {/snippet}
        </Tabs>

        {#if item}
          {const files = $derived(!release.uploads(item.name))}
          <!-- another tracker's is another: nothing half typed is carried over -->
          {#key item.name}
            <div role="tabpanel" aria-labelledby="{uid}-tab-{item.name}" class="space-y-5 pt-4">
              <label class="flex w-fit items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  class="size-4 accent-primary"
                  checked={release.selected(item)}
                  onchange={(e) => release.select(item, e.currentTarget.checked)}
                />
                <span>{files ? `Make the files for ${item.label}` : `Send it to ${item.label}`}</span>
              </label>
              {#if files}
                <p class="text-sm text-muted-foreground">Not uploaded: only its torrent and NFO are made.</p>
              {/if}

              {#if item.problem}
                <div class="space-y-2 rounded-md border border-warning/60 p-3">
                  <p class="font-medium text-warning wrap-anywhere">{item.problem}</p>
                  {#if item.dupes.length}<DupeList dupes={item.dupes} />{/if}
                </div>
              {/if}

              <div>
                <p class="text-sm font-medium">Title</p>
                {#if item.title}<p class="font-mono text-sm wrap-anywhere">{item.title}</p>
                {:else}<p class="text-sm text-muted-foreground">This tracker makes its own title.</p>{/if}
              </div>

              {#if !files && release.uploadOptions(item.name).length}
                <div class="space-y-2">
                  <p class="text-sm font-medium">
                    Upload options <span class="font-normal text-muted-foreground">for this release only</span>
                  </p>
                  <TrackerOptions {release} name={item.name} label={item.label} />
                </div>
              {/if}

              <NfoEditor {release} sent={item} preview />

              <div class="space-y-1.5">
                <p class="text-sm font-medium">
                  Screenshots:
                  <span class="font-normal">
                    {item.screenshots || 'none'}{item.image_host ? `, to ${item.image_host}` : ''}
                  </span>
                </p>
                {#if hostless(item)}
                  <p class="text-sm text-warning">No image host is picked for it, so it gets no screenshots.</p>
                {/if}
                {#if item.screenshots && shots.length}<ShotStrip {shots} />{/if}
              </div>
            </div>
          {/key}
        {/if}
      </div>
    {/if}
  </div>

  <div class="space-y-2 border-t p-4">
    {#if release.error}<p class="text-destructive wrap-anywhere" role="alert">{release.error}</p>{/if}
    {#if !release.view.ready}
      <p class="text-sm text-muted-foreground" role="status">
        {#if ['needs_input', 'error'].includes(release.view.state)}
          It is not ready yet: something on its page needs you first.
        {:else if release.view.blocked_by}Waiting for {release.view.blocked_by} to finish…
        {:else}Working it out…{/if}
      </p>
    {:else if !release.going.length}<p class="text-sm text-warning">Every tracker is left out.</p>
    {:else if left.length}
      <p class="text-sm text-muted-foreground">Left out: {left.map((row) => row.label).join(', ')}.</p>
    {/if}
    <div class="flex flex-wrap justify-end gap-2">
      <Button variant="ghost" onclick={onclose}>Back</Button>
      {#if page}<Button variant="outline" href={page}>Open it</Button>{/if}
      <Button disabled={!can} onclick={go}>
        {#if approving}<CheckIcon />Approve for {many(release.going.length)}
        {:else}<CloudUploadIcon />{busy
            ? 'Starting…'
            : release.going.length && !sent
              ? `Make files for ${many(release.going.length)}`
              : `Upload to ${many(sent)}`}{/if}
      </Button>
    </div>
  </div>
</Modal>
