<script lang="ts">
  // A run's question, one form per shape, as the terminal prompter and the full-screen interface put them. The server
  // holds the answer to the question's shape (check_answer) and says what is wrong with one that does not fit.
  import ExternalLinkIcon from '@lucide/svelte/icons/external-link'
  import { untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { Question, ReviewAnswer } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import MovePreview from './MovePreview.svelte'
  import PairList from './PairList.svelte'
  import PathInput from './PathInput.svelte'
  import ReviewForm from './ReviewForm.svelte'

  let {
    question,
    onanswer,
    onstop,
    stopLabel = 'Stop here',
    hints = true,
    release,
  }: {
    question: Question
    /** Gives the answer; throws (with the server's reason) when it does not fit. */
    onanswer: (value: unknown) => Promise<void>
    onstop?: () => void
    stopLabel?: string
    /** Show how the command line answers it, and its id. */
    hints?: boolean
    /** The release it is about, to look into its files and change what was matched. */
    release?: Release
  } = $props()

  const uid = $props.id()
  let busy = $state(false)
  let problem = $state('')

  // one value per shape; each starts at the question's default (a new question remounts the form: {#key})
  const q = untrack(() => question)
  // with none suggested the first is not ticked either: it would look like the right one
  let choice = $state(typeof q.default === 'string' ? q.default : q.options.length === 1 ? q.options[0].value : '')
  let ticked = $state<string[]>(Array.isArray(q.default) ? (q.default as string[]) : [])
  let text = $state(typeof q.default === 'string' || typeof q.default === 'number' ? String(q.default) : '')
  let fields = $state<Record<string, string>>(
    Object.fromEntries((q.fields ?? []).map((f) => [f.name, f.default ?? ''])),
  )
  const given = (q.default && typeof q.default === 'object' ? q.default : {}) as Record<string, string>
  let rows = $state<Record<string, string>>(
    Object.fromEntries((q.rows ?? []).map((r) => [r.value, given[r.value] ?? ''])),
  )
  let review = $state<ReviewAnswer>({
    trackers: (q.trackers ?? []).filter((t) => t.selected).map((t) => t.name),
    nfos: {},
  })
  let picks = $state<number[]>([...(q.automatic ?? [])])

  async function send(value: unknown) {
    busy = true
    problem = ''
    try {
      await onanswer(value)
    } catch (err) {
      problem = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  function value(): unknown {
    switch (question.shape) {
      case 'choice':
        return question.options.length ? choice : text
      case 'multi':
        // in the question's order, whatever order they were ticked in
        return question.options.map((o) => o.value).filter((v) => ticked.includes(v))
      case 'fields': {
        const tokens = question.kind === 'prompt_tokens'
        return Object.fromEntries(Object.entries(fields).filter(([, v]) => tokens || v !== ''))
      }
      case 'mapping':
        return Object.fromEntries(Object.entries(rows).map(([row, v]) => [row, v === '' ? null : v]))
      case 'review':
        return $state.snapshot(review)
      case 'images':
        if (!question.images?.length) return text.trim() || 'auto'
        return picksAnswer()
      default:
        return text
    }
  }

  // "auto" when the picks are the automatic ones, as the review page answers
  function picksAnswer(): string {
    const chosen = [...picks].sort((a, b) => a - b)
    const auto = [...(question.automatic ?? [])].sort((a, b) => a - b)
    if (chosen.length === auto.length && chosen.every((n, i) => n === auto[i])) return 'auto'
    return chosen.join(',')
  }

  let size = $derived(question.comparison ? 2 : 1)
  let pickProblem = $derived.by(() => {
    if (question.shape !== 'images') return ''
    const images = picks.length * size
    if (!picks.length) return 'nothing picked'
    if (question.minimum && images < question.minimum) return `needs at least ${Math.ceil(question.minimum / size)}`
    if (question.maximum && images > question.maximum) return `at most ${Math.floor(question.maximum / size)} allowed`
    return ''
  })

  function togglePick(n: number) {
    picks = picks.includes(n) ? picks.filter((p) => p !== n) : [...picks, n]
  }

  const limits = (min?: number, max?: number) =>
    [min ? `at least ${min}` : '', max ? `at most ${max}` : ''].filter(Boolean).join(' and ')
</script>

<form
  class="space-y-4"
  onsubmit={(e) => {
    e.preventDefault()
    // a review goes out by its button alone, not by Enter somewhere in it
    if (question.shape !== 'review') send(value())
  }}
>
  <p class="font-medium wrap-anywhere whitespace-pre-wrap">{question.prompt}</p>

  {#if question.shape === 'confirm'}
    {#if question.pairs?.length}
      <PairList pairs={question.pairs} {release} />
    {:else if question.listing?.length}
      <ul class="max-h-60 overflow-y-auto rounded-md border bg-muted/30 p-2 font-mono text-xs">
        {#each question.listing as line, i (i)}<li class="break-all">{line}</li>{/each}
      </ul>
    {/if}
    {#if question.move}<MovePreview move={question.move} />{/if}
    <div class="flex gap-2">
      <Button
        type="button"
        disabled={busy}
        variant={question.default ? 'default' : 'outline'}
        onclick={() => send(true)}
      >
        Yes
      </Button>
      <Button
        type="button"
        disabled={busy}
        variant={question.default ? 'outline' : 'default'}
        onclick={() => send(false)}
      >
        No
      </Button>
    </div>
  {:else if question.shape === 'choice' && question.options.length}
    <fieldset
      class={['space-y-1 overflow-y-auto', question.options.some((o) => o.about) ? 'max-h-[32rem]' : 'max-h-96']}
    >
      <legend class="sr-only">Choices</legend>
      {#each question.options as option, i (option.value)}
        {#if option.about}
          {const { title, year, kind, original, plot, poster, source, link } = $derived(option.about)}
          <div class="flex items-start gap-3 rounded-md px-2 py-1.5 hover:bg-accent">
            <label class="flex min-w-0 flex-1 cursor-pointer items-start gap-3">
              <input
                type="radio"
                class="mt-1 accent-primary"
                name="choice"
                required
                aria-labelledby="{uid}-{i}-title"
                aria-describedby="{uid}-{i}-plot"
                value={option.value}
                bind:group={choice}
              />
              {#if poster.startsWith('https://')}
                <img
                  src={poster}
                  alt=""
                  class="h-24 w-16 shrink-0 rounded bg-muted object-cover"
                  width="64"
                  height="96"
                  loading="lazy"
                  referrerpolicy="no-referrer"
                />
              {:else}
                <span class="grid h-24 w-16 shrink-0 place-items-center rounded bg-muted text-xs text-muted-foreground">
                  No poster
                </span>
              {/if}
              <span class="min-w-0 space-y-1">
                <span id="{uid}-{i}-title" class="block">
                  <span class="font-medium">{title}{year ? ` (${year})` : ''}</span>
                  <span class="block text-sm text-muted-foreground">
                    {[kind, original && `originally ${original}`, source].filter(Boolean).join(' · ')}
                  </span>
                </span>
                <span id="{uid}-{i}-plot" class="line-clamp-3 max-w-prose text-sm">{plot || 'No plot is listed.'}</span>
              </span>
            </label>
            {#if link.startsWith('https://')}
              <a class="shrink-0 text-sm text-primary underline" href={link} target="_blank" rel="noopener noreferrer">
                Its page<span class="sr-only"> on {source}</span>
              </a>
            {/if}
          </div>
        {:else}
          <label class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-accent">
            <input
              type="radio"
              class="mt-1 accent-primary"
              name="choice"
              required
              value={option.value}
              bind:group={choice}
            />
            <span class="wrap-anywhere" title={option.title}>{option.label}</span>
          </label>
        {/if}
      {/each}
    </fieldset>
  {:else if question.shape === 'multi'}
    <fieldset class="max-h-96 space-y-1 overflow-y-auto">
      <legend class="text-sm text-muted-foreground">
        Tick each that applies{limits(question.minimum, question.maximum)
          ? `; choose ${limits(question.minimum, question.maximum)}`
          : ''}
      </legend>
      {#each question.options as option (option.value)}
        <label class="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1.5 hover:bg-accent">
          <input type="checkbox" class="mt-1 accent-primary" value={option.value} bind:group={ticked} />
          <span class="wrap-anywhere" title={option.title}>{option.label}</span>
        </label>
      {/each}
    </fieldset>
  {:else if question.shape === 'fields'}
    <div class="grid gap-3">
      {#each question.fields ?? [] as field (field.name)}
        <div class="space-y-1.5">
          <label for="field-{field.name}" class="text-sm font-medium">
            {field.title}{field.required ? '' : ' (optional)'}
          </label>
          {#if field.kind === 'path'}
            <PathInput
              id="field-{field.name}"
              placeholder="a file or folder on the server"
              bind:value={fields[field.name]}
            />
          {:else}
            <Input
              id="field-{field.name}"
              type={field.kind === 'secret' ? 'password' : 'text'}
              autocomplete={field.kind === 'secret' ? 'off' : undefined}
              bind:value={fields[field.name]}
            />
          {/if}
        </div>
      {/each}
    </div>
  {:else if question.shape === 'mapping'}
    <div
      class="grid max-h-[28rem] grid-cols-[minmax(0,1fr)_minmax(0,1fr)] items-center gap-x-3 gap-y-2 overflow-y-auto"
    >
      {#each question.rows ?? [] as row, i (row.value)}
        <label for="row-{i}" class="text-sm break-all">{row.label}</label>
        {#if question.episodes}
          <Input id="row-{i}" placeholder="S01E02" bind:value={rows[row.value]} />
        {:else}
          <select
            id="row-{i}"
            class="rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
            bind:value={rows[row.value]}
          >
            <option value="">{question.optional ? 'none' : 'Choose…'}</option>
            {#each question.options as option (option.value)}<option value={option.value}>{option.label}</option>{/each}
          </select>
        {/if}
      {/each}
    </div>
    {#if question.episodes}<p class="text-sm text-muted-foreground">
        Give each file's season and episode, e.g. S01E02.
      </p>{/if}
  {:else if question.shape === 'review'}
    <ReviewForm {question} bind:answer={review} />
  {:else if question.shape === 'images' && question.images?.length}
    <div
      class="sticky top-0 z-10 flex flex-wrap items-center gap-3 rounded-md border bg-background/95 p-2 backdrop-blur"
    >
      <span class={pickProblem ? 'font-medium text-warning' : ''} aria-live="polite">
        {picks.length}
        {question.comparison ? 'comparison pairs' : 'screenshots'} picked{pickProblem ? ` (${pickProblem})` : ''}
      </span>
      <Button type="button" variant="outline" size="sm" onclick={() => (picks = [...(question.automatic ?? [])])}>
        Back to automatic
      </Button>
      <Button type="button" variant="outline" size="sm" onclick={() => (picks = [])}>Clear</Button>
      {#if question.review_page}
        <a
          href={question.review_page}
          target="_blank"
          rel="noopener"
          class="ml-auto inline-flex items-center gap-1 text-sm text-primary hover:underline"
        >
          Full-size review page <ExternalLinkIcon class="size-3.5" />
        </a>
      {/if}
    </div>
    <ol class="grid gap-3 sm:grid-cols-2">
      {#each question.images as group, i (i)}
        <li class={['rounded-lg border-2 bg-card p-2', picks.includes(i + 1) ? 'border-success' : 'border-border']}>
          <label class="mb-1.5 flex cursor-pointer items-center gap-2 font-medium">
            <input
              type="checkbox"
              class="accent-primary"
              checked={picks.includes(i + 1)}
              onchange={() => togglePick(i + 1)}
            />
            {i + 1}
            {#if question.automatic?.includes(i + 1)}<span class="text-xs font-normal text-muted-foreground">
                automatic pick
              </span>{/if}
          </label>
          <div class="grid auto-cols-fr grid-flow-col gap-1">
            {#each group as image (image.url)}
              <a href={image.url} target="_blank" rel="noopener" title={image.name}>
                <img src={image.url} alt={image.name} loading="lazy" class="w-full rounded" />
              </a>
            {/each}
          </div>
        </li>
      {/each}
    </ol>
  {:else if question.shape === 'text' && question.path}
    <PathInput
      id="answer-path"
      label="Answer"
      pick={question.path}
      start={question.start}
      placeholder={question.path === 'folder' ? 'a folder on the server' : 'a file on the server'}
      bind:value={text}
    />
  {:else}
    <!-- free text; also a screenshot pick whose images are not shown (a saved job) -->
    <Input
      aria-label="Answer"
      type={question.numeric ? 'number' : 'text'}
      placeholder={question.shape === 'images'
        ? `screenshot numbers 1-${question.candidates ?? ''}, e.g. 1,4,7, or auto`
        : question.optional
          ? 'empty to skip'
          : ''}
      bind:value={text}
    />
  {/if}

  {#if problem}<p class="text-destructive" role="alert">{problem}</p>{/if}

  <div class="flex flex-wrap items-center gap-2 empty:hidden">
    {#if question.shape === 'review'}
      <Button type="button" disabled={busy || !review.trackers.length} onclick={() => send(value())}>
        {busy
          ? 'Sending…'
          : `Upload to ${review.trackers.length} ${review.trackers.length === 1 ? 'tracker' : 'trackers'}`}
      </Button>
    {:else if question.shape !== 'confirm'}
      <Button type="submit" disabled={busy || Boolean(pickProblem)}>{busy ? 'Sending…' : 'Answer'}</Button>
    {/if}
    {#if onstop}
      <Button type="button" variant="ghost" disabled={busy} onclick={onstop}>{stopLabel}</Button>
    {/if}
    {#if hints}
      <span class="ml-auto font-mono text-xs text-muted-foreground" title="The question's id">{question.id}</span>
    {/if}
  </div>
  {#if onstop && Object.keys(review.nfos).length}
    <p class="text-xs text-muted-foreground">Stopping saves the job without the changes made to its NFOs here.</p>
  {/if}
  {#if hints && question.hint && question.shape !== 'review'}
    <p class="text-xs text-muted-foreground">Answered in advance with: {question.hint}</p>
  {/if}
</form>
