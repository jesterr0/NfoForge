<script lang="ts">
  // In the side menu when there is a newer NfoForge: what is new in it, and installing it where that can be done.
  import CircleArrowUpIcon from '@lucide/svelte/icons/circle-arrow-up'
  import { onMount } from 'svelte'
  import { Button, buttonVariants } from '$lib/components/ui/button'
  import { api, type Update } from '$lib/api'
  import { comesBack } from '$lib/restart'
  import Modal from './Modal.svelte'
  import ProgressBar from './ProgressBar.svelte'
  import Tip from './Tip.svelte'

  let { profile, compact }: { profile: string; compact: boolean } = $props()

  const HOURS = 60 * 60 * 1000
  const STEPS: Record<Update['step'], string> = {
    '': '',
    downloading: 'Downloading',
    checking: 'Unpacking and trying it',
    waiting: 'Waiting for the upload to end',
    restarting: 'NfoForge is starting again',
  }

  let update = $state<Update | null>(null)
  let open = $state(false)
  let error = $state('')
  let asking = $state(false)
  let following = false
  const installing = $derived(asking || Boolean(update?.step))
  const problem = $derived(error || update?.error || '')

  async function look() {
    // the page works as well without knowing
    const found = await api.update(profile).catch(() => null)
    if (!found || installing) return
    update = found
    if (found.step) void follow()
  }

  $effect(() => {
    if (profile) void look()
  })
  onMount(() => {
    const timer = setInterval(look, 12 * HOURS)
    return () => clearInterval(timer)
  })

  async function install() {
    if (!update?.latest || installing) return
    asking = true
    error = ''
    try {
      update = await api.installUpdate(update.latest)
      void follow()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      asking = false
    }
  }

  /** Keeps up with an installation until it fails or the new NfoForge answers. */
  async function follow() {
    if (following) return
    following = true
    const started = (await api.health().catch(() => null))?.started
    while (update?.step && update.step !== 'restarting') {
      await new Promise((done) => setTimeout(done, 1000))
      const now = await api.update(profile).catch(() => null)
      if (!now) break // it has ended, to start again
      update = now
    }
    if (update?.step && started) {
      update.step = 'restarting'
      update.percent = null
      if (!(await comesBack(started, 180))) {
        update.step = ''
        error = 'NfoForge did not come back. Start NfoForge.exe again.'
      }
    }
    following = false
  }
</script>

{#if update && (update.latest || problem)}
  {const label = $derived(problem ? 'Update failed' : `${update.latest} is out`)}
  <div class="mb-3 px-2">
    <Tip side="right" class="grid" text={compact ? label : undefined}>
      <Button
        variant="outline"
        size={compact ? 'icon' : 'sm'}
        class={compact ? '' : 'justify-start gap-2'}
        aria-label={compact ? label : undefined}
        onclick={() => (open = true)}
      >
        <CircleArrowUpIcon class="text-primary" />{#if !compact}{label}{/if}
      </Button>
    </Tip>
  </div>
{/if}

{#if open && update}
  {const url = $derived(update.url)}
  <Modal
    title={update.latest ? `NfoForge ${update.latest}` : 'Update'}
    class="w-[min(40rem,calc(100vw-2rem))]"
    onclose={() => (open = false)}
  >
    <div class="min-h-0 space-y-4 overflow-y-auto p-4 text-sm">
      <p class="text-muted-foreground">You have {update.current}.</p>
      {#if update.notes}
        <!-- it can scroll, so the keyboard has to reach it -->
        <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
        <div
          class="max-h-72 overflow-y-auto rounded-md border bg-muted/40 p-3 wrap-anywhere whitespace-pre-wrap"
          role="region"
          aria-label="What is new"
          tabindex="0"
        >
          {update.notes}
        </div>
      {/if}
      {#if update.latest && !update.can_install}
        <p>
          This NfoForge can't replace itself from here. Get the new one the way you got this one: from the release's
          page, with <code>docker pull</code>, or with <code>git pull</code>.
        </p>
      {/if}
      {#if installing}
        <ProgressBar
          progress={{
            stage: '',
            message: STEPS[update.step] || 'Starting',
            current: null,
            total: null,
            percent: update.step === 'downloading' ? update.percent : null,
          }}
        />
      {/if}
      <p class="sr-only" role="status">{STEPS[update.step]}</p>
      {#if problem}<p class="text-destructive" role="alert">{problem}</p>{/if}
    </div>
    <div class="flex flex-wrap justify-end gap-2 border-t p-4">
      <Button variant="outline" onclick={() => (open = false)}>Close</Button>
      {#if url}
        <a class={buttonVariants({ variant: 'outline' })} href={url} target="_blank" rel="noreferrer">Release page</a>
      {/if}
      {#if update.can_install}
        <Button disabled={installing} onclick={install}>Install and restart</Button>
      {/if}
    </div>
  </Modal>
{/if}
