<script lang="ts">
  // One file and the episode it is. What is typed is sent when the box is left, once it has both numbers.
  import PencilIcon from '@lucide/svelte/icons/pencil'
  import UndoIcon from '@lucide/svelte/icons/undo-2'
  import { onDestroy, tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { DraftEpisode, EpisodeEdit } from '$lib/api'
  import type { Release } from '$lib/release.svelte'

  let {
    release,
    file,
    season: usual,
    listed,
  }: {
    release: Release
    file: DraftEpisode
    /** The season of the other files, taken when none is typed. */
    season: number | null
    /** Whether TVDB lists this show's episodes. */
    listed: boolean
  } = $props()

  const uid = $props.id()
  const given = $derived<EpisodeEdit | undefined>(release.request.episode_map[file.file])

  /** The episodes as they are typed: 1, 1-2 or 1,3. */
  function spec(numbers: number[]): string {
    const [first, last] = [numbers[0], numbers.at(-1)]
    if (first === undefined || last === undefined) return ''
    if (numbers.length > 1 && last - first === numbers.length - 1) return `${first}-${last}`
    return numbers.join(',')
  }

  // each follows the server until it is typed in, and again once the server has another value
  // (through these: the same value arriving again must not take away what is being typed)
  const knownSeason = $derived(String(file.season ?? ''))
  const knownEpisodes = $derived(spec(file.episodes))
  let season = $derived(knownSeason)
  let episodes = $derived(knownEpisodes)
  let problem = $state('')
  let naming = $state(false)
  let titleBox = $state<HTMLInputElement | null>(null)

  const unsent = $derived(season !== knownSeason || episodes !== knownEpisodes)
  $effect(() => {
    release.typing[uid] = unsent
  })
  onDestroy(() => delete release.typing[uid])

  const note = $derived.by(() => {
    switch (file.problem) {
      case 'unmatched':
        return 'No episode yet'
      case 'shared':
        return 'Another file has this episode too'
      case 'unlisted':
        return listed ? 'TVDB does not list it in this numbering' : ''
      case 'title':
        return file.suggested === null
          ? "The file name's title is another one"
          : `The file name's title is episode ${file.suggested}'s`
      case 'guessed':
        return 'Matched by its title, not a number'
      default:
        return ''
    }
  })

  async function send(edit: EpisodeEdit | null) {
    problem = ''
    try {
      await release.setEpisode(file.file, edit)
    } catch (err) {
      // the server names the file, which is on this row already
      const text = err instanceof Error ? err.message : String(err)
      const reason = text.startsWith(`${file.file}: `) ? text.slice(file.file.length + 2) : text
      problem = reason.charAt(0).toUpperCase() + reason.slice(1)
    }
  }

  function sendNumbers() {
    const typed = season.trim() || (usual === null ? '' : String(usual))
    if (!unsent || !typed || !episodes.trim()) return
    if (!/^\d+$/.test(typed)) {
      problem = 'A season is a number; 0 is for specials.'
      return
    }
    void send({ season: Number(typed), episodes: episodes.trim() })
  }

  async function rename() {
    naming = true
    await tick()
    titleBox?.focus()
  }
  function sendTitle(title: string) {
    naming = false
    if (title.trim() !== (given?.title ?? '')) void send({ title: title.trim() })
  }
  const onEnter = (e: KeyboardEvent & { currentTarget: HTMLInputElement }) => {
    if (e.key === 'Enter') e.currentTarget.blur()
  }
</script>

<tr class="border-b align-top last:border-0 @max-2xl:flex @max-2xl:flex-wrap @max-2xl:gap-x-3 @max-2xl:py-2">
  <th
    scope="row"
    id="{uid}-file"
    class="px-3 py-3 font-mono text-xs font-normal break-all @max-2xl:w-full @max-2xl:py-1"
  >
    {file.file}
  </th>
  <td class="px-2 py-1.5 @max-2xl:pl-3">
    <span class="text-xs text-muted-foreground @2xl:sr-only" id="{uid}-season">Season</span>
    <Input
      class="w-16 tabular-nums"
      inputmode="numeric"
      placeholder={file.season === null && usual !== null ? String(usual) : ''}
      aria-labelledby="{uid}-season {uid}-file"
      aria-describedby={problem ? `${uid}-problem` : undefined}
      aria-invalid={problem ? 'true' : undefined}
      bind:value={season}
      onblur={sendNumbers}
      onkeydown={onEnter}
    />
  </td>
  <td class="px-2 py-1.5">
    <span class="text-xs text-muted-foreground @2xl:sr-only" id="{uid}-episodes">Episodes</span>
    <Input
      class="w-24 tabular-nums"
      aria-labelledby="{uid}-episodes {uid}-file"
      aria-describedby={problem ? `${uid}-problem` : undefined}
      aria-invalid={problem ? 'true' : undefined}
      bind:value={episodes}
      onblur={sendNumbers}
      onkeydown={onEnter}
    />
  </td>
  <td class="px-3 py-1.5 @max-2xl:w-full">
    <div class="flex min-h-8 items-center gap-1">
      {#if naming}
        <Input
          bind:ref={titleBox}
          placeholder={file.name ?? ''}
          aria-label="Title of {file.file}"
          value={given?.title ?? ''}
          onblur={(e) => sendTitle(e.currentTarget.value)}
          onkeydown={onEnter}
        />
      {:else}
        <span class="min-w-0 wrap-anywhere">{given?.title ?? file.name ?? ''}</span>
        {#if file.season !== null}
          <Button
            variant="ghost"
            size="icon-xs"
            title="Change the title"
            aria-label="Change the title of {file.file}"
            onclick={rename}
          >
            <PencilIcon />
          </Button>
        {/if}
      {/if}
      {#if given}
        <span class="ml-auto flex shrink-0 items-center gap-1 text-xs text-muted-foreground">
          set by you
          <Button
            variant="ghost"
            size="icon-xs"
            title="Back to how it was matched"
            aria-label="Back to how {file.file} was matched"
            onclick={() => void send(null)}
          >
            <UndoIcon />
          </Button>
        </span>
      {/if}
    </div>
    {#if note}
      <p class="flex flex-wrap items-center gap-2 text-xs text-warning">
        {note}
        {#if file.suggested !== null && file.season !== null}
          <Button
            size="xs"
            variant="outline"
            onclick={() => void send({ season: file.season!, episodes: [file.suggested!] })}
          >
            Use {file.suggested}
          </Button>
        {/if}
      </p>
    {/if}
    {#if problem}<p id="{uid}-problem" class="text-xs text-destructive" role="alert">{problem}</p>{/if}
  </td>
</tr>
