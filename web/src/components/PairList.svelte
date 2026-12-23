<script lang="ts">
  // Each encode beside the source it was made from, so a wrong pair stands out: what should agree is marked where it
  // does not, and the bars draw both lengths to one scale. The checks are one word each, with the rest on hover, tap
  // or focus.
  import ArrowRightIcon from '@lucide/svelte/icons/arrow-right'
  import CircleCheckIcon from '@lucide/svelte/icons/circle-check'
  import CircleXIcon from '@lucide/svelte/icons/circle-x'
  import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert'
  import { Popover } from 'bits-ui'
  import { Button } from '$lib/components/ui/button'
  import type { Pair, PairCheck } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import FrameCompare from './release/FrameCompare.svelte'
  import SourceFix from './release/SourceFix.svelte'

  let {
    pairs,
    release,
  }: {
    pairs: Pair[]
    /** The release they are of, to compare frames and to pick another source. */
    release?: Release
  } = $props()

  let comparing = $state<number | null>(null)
  let fixing = $state('')

  const off = (pair: Pair) => pair.checks.filter((check) => check.state !== 'pass')
  const flagged = $derived(pairs.filter((pair) => pair.problems.length || off(pair).length))
  let onlyFlagged = $state(false)
  const shown = $derived(onlyFlagged && flagged.length ? flagged : pairs)
  const longest = $derived(Math.max(1, ...pairs.flatMap((pair) => pair.lengths)))

  const LOOKS = {
    pass: { icon: CircleCheckIcon, tone: 'text-success', word: 'passed' },
    warn: { icon: TriangleAlertIcon, tone: 'text-warning', word: 'warning' },
    fail: { icon: CircleXIcon, tone: 'text-destructive', word: 'failed' },
  } as const

  const worst = (checks: PairCheck[]) =>
    (['fail', 'warn'] as const).find((state) => checks.some((check) => check.state === state)) ?? 'pass'

  function verdict(checks: PairCheck[]): string {
    const state = worst(checks)
    if (state === 'pass') return checks.length === 1 ? 'Check passed' : `All ${checks.length} checks passed`
    const count = checks.filter((check) => check.state === state).length
    if (state === 'fail') return `${count} failed`
    return `Passed, ${count} ${count === 1 ? 'warning' : 'warnings'}`
  }

  function groups(checks: PairCheck[]): [string, PairCheck[]][] {
    const found = new Map<string, PairCheck[]>()
    for (const check of checks) found.set(check.group, [...(found.get(check.group) ?? []), check])
    return [...found]
  }
</script>

{#snippet side(pair: Pair, which: 'source' | 'encode')}
  {const length = $derived(pair.lengths[which === 'source' ? 0 : 1])}
  <div class="min-w-0 space-y-1">
    <p class="text-xs font-medium text-muted-foreground">{which === 'source' ? 'Source' : 'Encode'}</p>
    <p class="text-sm wrap-anywhere">{pair[which]}</p>
    {#if length}
      <div class="h-1.5 rounded-full bg-border" aria-hidden="true">
        <div
          class={[
            'h-full rounded-full',
            pair.facts.some((fact) => fact.label === 'Length' && fact.match === false) ? 'bg-warning' : 'bg-success',
          ]}
          style:width="{(100 * length) / longest}%"
        ></div>
      </div>
    {/if}
    {#if pair.facts.length}
      <dl class="flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
        {#each pair.facts as fact (fact.label)}
          <div class="flex gap-1">
            <dt class="text-muted-foreground">{fact.label}</dt>
            <dd class={['tabular-nums', fact.match === false && 'font-semibold text-warning']}>{fact[which]}</dd>
          </div>
        {/each}
      </dl>
    {/if}
  </div>
{/snippet}

<div class="space-y-2">
  {#if pairs.length > 1}
    <div class="flex min-h-8 flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <span>{pairs.length} encodes and their sources</span>
      {#if flagged.length && flagged.length < pairs.length}
        <Button
          type="button"
          size="sm"
          variant="outline"
          aria-pressed={onlyFlagged}
          onclick={() => (onlyFlagged = !onlyFlagged)}
        >
          {onlyFlagged ? 'Show all' : `Show the ${flagged.length} to look at`}
        </Button>
      {/if}
    </div>
  {/if}
  <ul
    class="well @container max-h-[32rem] divide-y overflow-y-auto rounded-md border"
    aria-label="Encodes and their sources"
  >
    {#each shown as pair, i (`${pair.encode}:${i}`)}
      <li class={['space-y-2 p-3', pair.problems.length && 'bg-warning/5']}>
        <div class="flex items-center gap-2">
          {#if pair.title}<span class="font-semibold tabular-nums">{pair.title}</span>{/if}
          {#if pair.checks.length}
            {const look = $derived(LOOKS[worst(pair.checks)])}
            <Popover.Root>
              <Popover.Trigger
                openOnHover
                openDelay={150}
                closeDelay={150}
                class="ml-auto flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <look.icon class={['size-4', look.tone]} />
                {verdict(pair.checks)}
                <span class="sr-only">for {pair.title || pair.encode}</span>
              </Popover.Trigger>
              <Popover.Portal>
                <!-- hovering must not take the focus from where it was -->
                <Popover.Content
                  side="left"
                  align="start"
                  sideOffset={6}
                  trapFocus={false}
                  onOpenAutoFocus={(e) => e.preventDefault()}
                  aria-label="Checks of {pair.title || pair.encode}"
                  class="z-50 max-h-(--bits-popover-content-available-height) w-80 max-w-[calc(100vw-2rem)] space-y-3 overflow-y-auto rounded-md border bg-popover p-3 text-sm text-popover-foreground shadow-md outline-none"
                >
                  {#each groups(pair.checks) as [group, checks] (group)}
                    <div class="space-y-1">
                      {#if group}<p class="text-xs font-semibold text-muted-foreground">{group}</p>{/if}
                      <ul class="space-y-1">
                        {#each checks as check, n (n)}
                          {const mark = $derived(LOOKS[check.state])}
                          <li class="flex items-start gap-1.5">
                            <mark.icon class={['mt-0.5 size-4 shrink-0', mark.tone]} aria-hidden="true" />
                            <span class="min-w-0 wrap-anywhere">
                              {check.name}<span class="sr-only">, {mark.word}</span>
                              {#if check.message}
                                <span class="block text-xs text-muted-foreground">{check.message}</span>
                              {/if}
                            </span>
                          </li>
                        {/each}
                      </ul>
                    </div>
                  {/each}
                </Popover.Content>
              </Popover.Portal>
            </Popover.Root>
          {/if}
        </div>
        <div class="grid gap-2 @xl:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] @xl:gap-4">
          {@render side(pair, 'source')}
          <ArrowRightIcon class="size-4 rotate-90 text-muted-foreground @xl:mt-5 @xl:rotate-0" aria-hidden="true" />
          {@render side(pair, 'encode')}
        </div>
        {#each pair.problems as problem, n (n)}
          <p class="flex items-start gap-1.5 text-sm font-medium text-warning">
            <TriangleAlertIcon class="mt-0.5 size-4 shrink-0" aria-hidden="true" />{problem}
          </p>
        {/each}
        {#each off(pair) as check, n (n)}
          <p class="text-sm">
            <span class={['font-medium', LOOKS[check.state].tone]}>{check.name}</span>{check.message
              ? `: ${check.message}`
              : ''}
          </p>
        {/each}
        {#if release && (pair.frames || pair.fix)}
          <div class="flex flex-wrap items-center gap-2">
            {#if pair.frames}
              <Button type="button" size="sm" variant="outline" onclick={() => (comparing = pairs.indexOf(pair))}>
                Compare frames<span class="sr-only">of {pair.title || pair.encode}</span>
              </Button>
            {/if}
            {#if pair.fix}
              <Button
                type="button"
                size="sm"
                variant="ghost"
                aria-expanded={fixing === pair.fix.id}
                onclick={() => (fixing = fixing === pair.fix!.id ? '' : pair.fix!.id)}
              >
                Wrong source?<span class="sr-only">{pair.title || pair.encode}</span>
              </Button>
              {#if pair.fix.given}<span class="text-xs text-muted-foreground">Source picked by you</span>{/if}
            {/if}
          </div>
          {#if pair.fix && fixing === pair.fix.id}
            <SourceFix {release} {pairs} {pair} onclose={() => (fixing = '')} />
          {/if}
        {/if}
        {#each pair.notes as note, n (n)}
          <p class="text-xs wrap-anywhere text-muted-foreground">{note}</p>
        {/each}
      </li>
    {/each}
  </ul>
</div>

{#if release && comparing !== null}
  <FrameCompare {release} {pairs} bind:number={comparing} onclose={() => (comparing = null)} />
{/if}
