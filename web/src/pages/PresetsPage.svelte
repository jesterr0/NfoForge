<script lang="ts">
  // Named answers for a release: each preset and only what it gives; the rest comes from the profile.
  import PencilIcon from '@lucide/svelte/icons/pencil'
  import PlusIcon from '@lucide/svelte/icons/plus'
  import Trash2Icon from '@lucide/svelte/icons/trash-2'
  import { Button } from '$lib/components/ui/button'
  import * as Card from '$lib/components/ui/card'
  import { api, type Preset } from '$lib/api'
  import Loader from '../components/Loader.svelte'
  import Modal from '../components/Modal.svelte'
  import PresetEditor from '../components/PresetEditor.svelte'

  let { name }: { name: string } = $props()

  let editing = $state<Preset | 'new' | null>(null)
  let deleting = $state<string | null>(null)
  let error = $state('')

  const WORDS: Record<string, string> = {
    trackers: 'Trackers',
    image_host: 'Image host',
    screenshot_count: 'Screenshots',
    no_screenshots: 'No screenshots',
    review_screenshots: 'Pick screenshots on a page',
    rename: 'Rename the files',
    filename_token: 'File name',
    mode: 'On the command line',
    skip_dupe_check: 'Skip the dupe check',
    review: 'Wait for my review',
    no_inject: "Don't add the torrent",
    token_overrides: 'Token values',
    prompt_tokens: 'Template answers',
    plugin_options: 'Plugin options',
  }
  const said = (value: string) => ({ true: 'Yes', false: 'No' })[value] ?? value

  async function remove(reload: () => void) {
    const preset = deleting!
    deleting = null
    error = ''
    try {
      await api.deletePreset(name, preset)
      reload()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  }
</script>

<Loader load={() => api.presets(name)}>
  {#snippet children(presets, reload)}
    <div class="mb-4 flex flex-wrap items-center gap-3">
      <p class="min-w-0 flex-1 basis-60 text-muted-foreground">
        A preset fills in a release when it is started. What it leaves open is up to the profile.
      </p>
      <Button onclick={() => (editing = 'new')}><PlusIcon />New preset</Button>
    </div>
    {#if error}<p class="mb-4 text-destructive" role="alert">{error}</p>{/if}
    {#if presets.length === 0}
      <p class="rounded-lg border border-dashed p-8 text-center text-muted-foreground">
        None yet. A release's page can also be saved as one.
      </p>
    {:else}
      <div class="grid gap-4 md:grid-cols-2">
        {#each presets as preset (preset.name)}
          <Card.Root>
            <Card.Header>
              <div class="flex items-center gap-1">
                <Card.Title class="min-w-0 flex-1 wrap-anywhere">{preset.name}</Card.Title>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Change {preset.name}"
                  onclick={() => (editing = preset)}
                >
                  <PencilIcon />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Delete {preset.name}"
                  onclick={() => (deleting = preset.name)}
                >
                  <Trash2Icon />
                </Button>
              </div>
            </Card.Header>
            <Card.Content>
              {#if Object.keys(preset.settings).length}
                <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                  {#each Object.entries(preset.settings) as [key, value] (key)}
                    <dt class="text-muted-foreground">{WORDS[key] ?? key}</dt>
                    <dd class="wrap-anywhere">{said(value)}</dd>
                  {/each}
                </dl>
              {:else}
                <p class="text-muted-foreground">Leaves everything to the profile.</p>
              {/if}
            </Card.Content>
          </Card.Root>
        {/each}
      </div>
    {/if}

    {#if editing}
      <PresetEditor
        profile={name}
        was={editing === 'new' ? null : editing.name}
        start={editing === 'new' ? {} : editing.values}
        onclose={() => (editing = null)}
        onsaved={() => {
          editing = null
          reload()
        }}
      />
    {/if}
    {#if deleting}
      <Modal title="Delete {deleting}?" onclose={() => (deleting = null)}>
        <div class="space-y-4 p-4">
          <p>Releases started with it stay as they are.</p>
          <div class="flex justify-end gap-2">
            <Button variant="outline" onclick={() => (deleting = null)}>Keep it</Button>
            <Button variant="destructive" onclick={() => remove(reload)}>Delete preset</Button>
          </div>
        </div>
      </Modal>
    {/if}
  {/snippet}
</Loader>
