<script lang="ts">
  // Every profile: open one, make one, copy one or delete one.
  import CopyIcon from '@lucide/svelte/icons/copy'
  import PlusIcon from '@lucide/svelte/icons/plus'
  import TrashIcon from '@lucide/svelte/icons/trash-2'
  import { toast } from 'svelte-sonner'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api } from '$lib/api'
  import { drafts } from '$lib/drafts.svelte'
  import { profile } from '$lib/profile.svelte'
  import Modal from './Modal.svelte'
  import SettingsCard from './SettingsCard.svelte'

  let { current, names }: { current: string; names: string[] } = $props()

  let making = $state<{ copyOf: string | null } | null>(null)
  let deleting = $state<string | null>(null)
  let newName = $state('')
  let error = $state('')
  let busy = $state(false)

  function ask(copyOf: string | null) {
    newName = copyOf ? `${copyOf} copy` : ''
    error = ''
    making = { copyOf }
  }

  async function run(work: () => Promise<void>) {
    busy = true
    error = ''
    try {
      await work()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  function make(e: SubmitEvent) {
    e.preventDefault()
    if (!making) return
    const { copyOf } = making
    void run(async () => {
      const { name } = await api.createProfile(newName, copyOf)
      making = null
      await profile.load()
      profile.choose(name)
      toast.success(`${name} is made, and open now`)
    })
  }

  function remove(name: string) {
    void run(async () => {
      const { kept } = await api.deleteProfile(name)
      deleting = null
      drafts.set(name, {})
      await profile.load()
      toast.success(`Deleted ${name}`, { description: `Its file is kept at ${kept}` })
    })
  }
</script>

<SettingsCard
  title="Profiles"
  note="Each has its own trackers, credentials, names and other settings. Templates and plugins are shared by all."
  flush
>
  {#snippet actions()}
    <Button size="sm" variant="outline" onclick={() => ask(null)}><PlusIcon /> New profile</Button>
  {/snippet}
  <ul class="divide-y" aria-label="Profiles">
    {#each names as name (name)}
      <li class="flex flex-wrap items-center gap-2 px-4 py-2.5">
        <span class="min-w-0 flex-1 font-medium break-words">{name}</span>
        {#if name === current}
          <span class="text-xs text-muted-foreground">open now</span>
        {:else}
          <Button size="sm" variant="outline" aria-label="Open {name}" onclick={() => profile.choose(name)}>
            Open
          </Button>
        {/if}
        <Button size="sm" variant="ghost" aria-label="Copy {name}" onclick={() => ask(name)}><CopyIcon /> Copy</Button>
        {#if names.length > 1}
          <Button
            size="sm"
            variant="ghost"
            aria-label="Delete {name}"
            onclick={() => {
              error = ''
              deleting = name
            }}
          >
            <TrashIcon /> Delete
          </Button>
        {/if}
      </li>
    {/each}
  </ul>
</SettingsCard>

{#if making}
  <Modal title={making.copyOf ? `Copy ${making.copyOf}` : 'New profile'} onclose={() => (making = null)}>
    <form class="space-y-4 p-4" onsubmit={make}>
      <div class="space-y-1.5">
        <label for="new-profile" class="text-sm font-medium">Name</label>
        <!-- svelte-ignore a11y_autofocus (the first field of a dialog) -->
        <Input
          id="new-profile"
          required
          autofocus
          aria-describedby={error ? 'new-profile-note new-profile-error' : 'new-profile-note'}
          bind:value={newName}
        />
      </div>
      <p id="new-profile-note" class="text-sm text-muted-foreground">
        {making.copyOf
          ? 'Takes over every saved setting and credential, except the folder for new releases: with two profiles on one folder, each release would get two drafts.'
          : 'Starts with the settings NfoForge comes with, and no trackers.'}
      </p>
      {#if error}<p id="new-profile-error" class="break-words text-destructive" role="alert">{error}</p>{/if}
      <div class="flex justify-end gap-2">
        <Button variant="ghost" onclick={() => (making = null)}>Cancel</Button>
        <Button type="submit" disabled={busy}>{making.copyOf ? 'Copy' : 'Create'}</Button>
      </div>
    </form>
  </Modal>
{/if}

{#if deleting}
  <Modal title="Delete {deleting}?" onclose={() => (deleting = null)}>
    <div class="space-y-4 p-4">
      <p>
        Its file, credentials included, is moved to the <span class="font-mono">old_configs</span> folder inside the profiles
        folder. Its releases stay in its working folder.
      </p>
      {#if error}<p class="break-words text-destructive" role="alert">{error}</p>{/if}
      <div class="flex justify-end gap-2">
        <!-- svelte-ignore a11y_autofocus (the safe button of a dialog) -->
        <Button variant="outline" autofocus onclick={() => (deleting = null)}>Keep it</Button>
        <Button variant="destructive" disabled={busy} onclick={() => deleting && remove(deleting)}>Delete</Button>
      </div>
    </div>
  </Modal>
{/if}
