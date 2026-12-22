<script lang="ts">
  // The frequencies a track holds, as a picture: whether a lossless track was made from a lossy one shows there.
  import { onDestroy, onMount } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { api } from '$lib/api'
  import { selectClass } from '$lib/form'
  import Modal from '../Modal.svelte'

  let { profile, id, onclose }: { profile: string; id: string; onclose: () => void } = $props()

  let sound = $state<{ file: string; tracks: string[] } | null>(null)
  let track = $state(0)
  let shown = $state('')
  let error = $state('')
  let latest = 0
  const words = (err: unknown) => (err instanceof Error ? err.message : String(err))

  async function draw() {
    const mine = ++latest
    URL.revokeObjectURL(shown)
    shown = ''
    error = ''
    try {
      const picture = await api.draftSpectrum(profile, id, track)
      if (mine === latest) shown = URL.createObjectURL(picture)
    } catch (err) {
      if (mine === latest) error = words(err)
    }
  }

  onMount(async () => {
    try {
      sound = await api.draftAudio(profile, id)
      if (sound.tracks.length) void draw()
    } catch (err) {
      error = words(err)
    }
  })
  onDestroy(() => {
    latest++
    URL.revokeObjectURL(shown)
  })
</script>

<Modal title="Check the audio" class="w-[min(80rem,calc(100vw-2rem))]" {onclose}>
  <div class="min-h-0 space-y-3 overflow-y-auto p-4 text-sm">
    {#if sound?.tracks.length}
      <div class="space-y-1.5">
        <label for="audio-track" class="font-medium">Track</label>
        <select id="audio-track" class={selectClass} bind:value={track} onchange={draw}>
          {#each sound.tracks as label, at (at)}<option value={at}>{label}</option>{/each}
        </select>
        <p class="text-xs wrap-anywhere text-muted-foreground">{sound.file}</p>
      </div>
      <!-- as large as the picture will be, so nothing jumps when it is there -->
      <div class="grid aspect-[1484/640] w-full place-items-center overflow-hidden rounded-md border bg-black">
        {#if shown}
          <img src={shown} alt="Frequencies of {sound.tracks[track]}" class="size-full object-contain" />
        {/if}
      </div>
    {/if}
    <p role="status" class="text-muted-foreground">
      {#if error}<span class="text-destructive">{error}</span>
      {:else if !sound}Reading the file…
      {:else if !sound.tracks.length}There is no audio in {sound.file}.
      {:else if !shown}Listening to five minutes from the middle. This can take a minute…
      {:else}
        Real lossless audio usually fades out toward the top. A hard edge along the whole length, often at 16 to 20 kHz,
        is a sign that it was made from a lossy track. It is a sign, not proof: some recordings end there by themselves.
      {/if}
    </p>
    <div class="flex justify-end"><Button variant="outline" onclick={onclose}>Close</Button></div>
  </div>
</Modal>
