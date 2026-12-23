<script lang="ts">
  // The NFO templates: pick one, write it, see it filled in, and say which trackers use it. The files belong to every
  // profile and are saved here, on their own; which tracker uses which is a setting, saved with the others.
  import CopyIcon from '@lucide/svelte/icons/copy'
  import DownloadIcon from '@lucide/svelte/icons/download'
  import MaximizeIcon from '@lucide/svelte/icons/maximize-2'
  import MinimizeIcon from '@lucide/svelte/icons/minimize-2'
  import PencilIcon from '@lucide/svelte/icons/pencil'
  import PlusIcon from '@lucide/svelte/icons/plus'
  import TrashIcon from '@lucide/svelte/icons/trash-2'
  import { onMount, tick, untrack } from 'svelte'
  import { toast } from 'svelte-sonner'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import {
    api,
    ApiError,
    type DraftRow,
    type SettingField,
    type Template,
    type TemplateHelper,
    type TemplateKind,
    type TemplateList,
    type TemplatePreview,
    type Tracker,
    type UserToken,
  } from '$lib/api'
  import { templateDrafts } from '$lib/drafts.svelte'
  import { title } from '$lib/jobs'
  import { layout } from '$lib/layout.svelte'
  import { byKey, valueOf, type SectionProps } from '$lib/form'
  import Modal from '../Modal.svelte'
  import SettingInput from '../SettingInput.svelte'
  import SettingsCard from '../SettingsCard.svelte'
  import TemplateEditor from '../TemplateEditor.svelte'
  import TokenList from '../TokenList.svelte'
  import TemplateCatalog from './TemplateCatalog.svelte'

  let {
    profile,
    group,
    edits = $bindable(),
    own = [],
    assigned,
    trackers,
    onchanged,
  }: SectionProps & {
    own?: UserToken[]
    /** Each tracker's `nfo_template` setting, by the tracker's name. */
    assigned: Record<string, SettingField>
    trackers: Tracker[]
    /** The templates there are changed: the form's choices are out of date. */
    onchanged: () => Promise<void>
  } = $props()

  let list = $state<TemplateList | null>(null)
  let open = $state<Template | null>(null)
  let error = $state('')
  let busy = $state(false)
  let view = $state<'write' | 'preview'>('write')
  let editor = $state<ReturnType<typeof TemplateEditor>>()

  const text = $derived(open ? (templateDrafts.get(open.name) ?? open.text) : '')
  const dirty = $derived(Boolean(open && text !== open.text))
  const message = (err: unknown) => (err instanceof Error ? err.message : String(err))

  function write(next: string) {
    if (!open) return
    if (next === open.text) templateDrafts.drop(open.name)
    else templateDrafts.set(open.name, next, open.version)
  }

  async function refresh(pick?: string) {
    try {
      list = await api.templates()
      const names = list.templates.map((t) => t.name)
      const name = pick ?? open?.name ?? names[0]
      if (name && names.includes(name)) await show(name)
      else open = null
    } catch (err) {
      error = message(err)
    }
  }
  async function show(name: string) {
    error = ''
    try {
      open = await api.template(name)
      prompts = {}
    } catch (err) {
      error = message(err)
    }
  }
  onMount(() => void refresh())

  async function save() {
    if (!open || !dirty || busy) return
    busy = true
    error = ''
    try {
      const saved = await api.saveTemplate(open.name, text, templateDrafts.version(open.name) ?? open.version)
      templateDrafts.drop(open.name)
      open = saved
      toast.success(`Saved ${saved.name}`)
    } catch (err) {
      error = message(err)
    } finally {
      busy = false
    }
  }

  // -- the preview, which also says what is wrong while writing
  // an example, or the id of a draft
  let source = $state<string>('movie')
  const fromDraft = $derived(source !== 'movie' && source !== 'series')
  let releases = $state<DraftRow[]>([])
  async function look() {
    // without them there are still the examples
    releases = (await api.drafts(profile).catch(() => [])).filter((row) => row.state !== 'uploading')
    if (fromDraft && !releases.some((row) => row.id === source)) source = 'movie'
  }
  onMount(() => void look())
  let again = $state(0)
  let prompts = $state<Record<string, string>>({})
  let preview = $state<TemplatePreview | null>(null)
  let previewError = $state('')
  let asked = 0
  $effect(() => {
    if (!open) return
    const about = fromDraft
      ? { draft: source, template: open.name }
      : { kind: source as TemplateKind, changes: $state.snapshot(edits) }
    const body = { text, prompts: $state.snapshot(prompts), ...about }
    void again
    return untrack(() => {
      const turn = ++asked
      let later: ReturnType<typeof setTimeout>
      const timer = setTimeout(async () => {
        try {
          const found = await api.previewTemplate(profile, body)
          if (turn !== asked) return
          ;[preview, previewError] = [found, '']
          if (found.waiting) later = setTimeout(() => again++, 2000)
        } catch (err) {
          // what is shown may be another release's
          if (turn === asked) [preview, previewError] = [null, message(err)]
        }
      }, 300)
      return () => {
        clearTimeout(timer)
        clearTimeout(later)
      }
    })
  })

  // -- which trackers use it
  let every = $state(false)
  const ready = $derived(new Set(trackers.filter((t) => t.credentials !== 'none').map((t) => t.name)))
  const users = $derived(
    Object.entries(assigned).filter(
      ([name, field]) => every || !trackers.length || ready.has(name) || valueOf(field, edits) === open?.name,
    ),
  )
  function assign(field: SettingField, on: boolean) {
    const next = on && open ? open.name : ''
    if (next === field.value) delete edits[field.path]
    else edits[field.path] = next
  }
  const uses = (name: string) => Object.values(assigned).filter((field) => valueOf(field, edits) === name).length
  const elsewhere = $derived([
    ...new Set(
      (list?.templates.find((t) => t.name === open?.name)?.used_by ?? [])
        .map((use) => use.profile)
        .filter((name) => name !== profile),
    ),
  ])

  // -- a new one, a copy, another name, and taking one away
  let making = $state<'new' | 'copy' | 'rename' | null>(null)
  let newName = $state('')
  let newKind = $state<TemplateKind>('movie')
  let makeError = $state('')
  function begin(what: 'new' | 'copy' | 'rename') {
    making = what
    newName = what === 'new' || !open ? '' : what === 'copy' ? `${open.name} copy` : open.name
    makeError = ''
  }
  async function make(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    makeError = ''
    try {
      if (making === 'rename' && open) {
        const was = open.name
        const { name } = await api.renameTemplate(was, newName)
        making = null
        templateDrafts.rename(was, name)
        for (const field of Object.values(assigned)) if (edits[field.path] === was) edits[field.path] = name
        await refresh(name)
        await onchanged()
        return
      }
      const made = await api.createTemplate(
        making === 'copy' ? { name: newName, text } : { name: newName, kind: newKind },
      )
      making = null
      view = 'write'
      await refresh(made.name)
      await onchanged()
    } catch (err) {
      makeError = message(err)
    } finally {
      busy = false
    }
  }

  let choosing = $state(false)
  async function added(made: Template) {
    choosing = false
    view = 'write'
    await refresh(made.name)
    await onchanged()
    toast.success(`Added ${made.name}`)
  }

  let deleting = $state(false)
  async function remove() {
    if (!open) return
    const name = open.name
    busy = true
    try {
      const gone = await api.deleteTemplate(profile, name)
      templateDrafts.drop(name)
      // nothing may be left pointing at it, saved or not
      for (const field of Object.values(assigned)) if (edits[field.path] === name) delete edits[field.path]
      open = null
      await refresh()
      await onchanged()
      toast.success(`Deleted ${name}`, { description: `The file is kept at ${gone.kept}` })
    } catch (err) {
      error = err instanceof ApiError ? err.message : message(err)
    } finally {
      busy = false
      deleting = false
    }
  }

  // the editor over the whole window: Esc or the same button brings the page back
  const full = $derived(layout.maximized && Boolean(open))
  $effect(() => {
    if (!open) layout.maximized = false
  })
  $effect(() => () => {
    layout.maximized = false
  })
  function onkeydown(e: KeyboardEvent) {
    // a dialog over it closes first
    if (e.key === 'Escape' && full && !e.defaultPrevented && !document.querySelector('dialog[open]'))
      layout.maximized = false
  }

  let helpers = $state<TemplateHelper[]>([])
  $effect(() => {
    // the list does without them when the profile does not load
    api.templateHelpers(profile).then(
      (found) => (helpers = found),
      () => (helpers = []),
    )
  })

  async function insert(name: string) {
    view = 'write'
    await tick()
    await editor?.insert(`{{ ${name} }}`)
  }

  const fields = $derived(byKey(group))
  const COLORS = ['block_syntax_color', 'variable_syntax_color', 'comment_syntax_color', 'warning_syntax_color']
  const rendering = $derived(group.fields.filter((f) => !COLORS.includes(f.key)))
  const color = (key: string) => String(valueOf(fields[key], edits) ?? '')
  const VIEWS = [
    { id: 'write', title: 'Write' },
    { id: 'preview', title: 'Preview' },
  ] as const
</script>

<svelte:window {onkeydown} />

<div class={full ? 'fixed inset-0 z-40 m-0! bg-card' : ''}>
  <SettingsCard title="NFO templates" flush fill={full}>
    {#snippet note()}
      Shared by every profile, in <span class="font-mono wrap-anywhere">{list?.folder ?? '…'}</span>
    {/snippet}
    {#snippet actions()}
      <Button variant="outline" size="sm" onclick={() => (choosing = true)}><DownloadIcon />From a repository</Button>
      <Button variant="outline" size="sm" onclick={() => begin('new')}><PlusIcon />New template</Button>
    {/snippet}

    {#if list && !list.templates.length}
      <p class="p-4 text-muted-foreground">
        None yet. A tracker with no template uploads without an NFO, so start with a new one.
      </p>
    {/if}
    {#if list?.templates.length}
      <div class="flex flex-wrap items-center gap-2 border-b px-4 py-3">
        <label for="template-pick" class="sr-only">Template</label>
        <select
          id="template-pick"
          class="min-w-48 flex-1 rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5 font-medium sm:flex-none"
          value={open?.name ?? ''}
          onchange={(e) => show(e.currentTarget.value)}
        >
          {#each list.templates as item (item.name)}
            {const count = $derived(uses(item.name))}
            <option value={item.name}>
              {item.name}{templateDrafts.get(item.name) !== undefined ? ' •' : ''}{count
                ? ` (${count} tracker${count === 1 ? '' : 's'})`
                : ''}
            </option>
          {/each}
        </select>
        <Button variant="ghost" size="sm" disabled={!open} onclick={() => begin('copy')}><CopyIcon />Copy</Button>
        <Button variant="ghost" size="sm" disabled={!open} onclick={() => begin('rename')}><PencilIcon />Rename</Button>
        <Button variant="ghost" size="sm" disabled={!open} onclick={() => (deleting = true)}>
          <TrashIcon />Delete
        </Button>
        <div class="ml-auto flex items-center gap-2">
          {#if dirty}
            <Button variant="ghost" size="sm" disabled={busy} onclick={() => open && templateDrafts.drop(open.name)}>
              Undo changes
            </Button>
          {/if}
          <Button size="sm" disabled={!dirty || busy} onclick={save}>Save template</Button>
          <Button
            variant="ghost"
            size="icon"
            disabled={!open}
            title={full ? 'Back to the page (Esc)' : 'Fill the window'}
            aria-label={full ? 'Back to the page' : 'Fill the window'}
            onclick={() => (layout.maximized = !full)}
          >
            {#if full}<MinimizeIcon />{:else}<MaximizeIcon />{/if}
          </Button>
        </div>
      </div>
    {/if}
    {#if error}<p class="border-b px-4 py-3 text-destructive" role="alert">{error}</p>{/if}

    {#if open}
      <div
        class={[
          'grid',
          full
            ? 'min-h-0 flex-1 grid-rows-[minmax(0,1fr)_12rem] lg:grid-cols-[minmax(0,1fr)_22rem] lg:grid-rows-1'
            : 'lg:grid-cols-[minmax(0,1fr)_17rem]',
        ]}
      >
        <div class={['min-w-0 space-y-3 p-4', full && 'flex min-h-0 flex-col overflow-y-auto']}>
          <div class="flex flex-wrap items-center gap-3">
            <div class="flex rounded-md border bg-background p-0.5" role="group" aria-label="Show">
              {#each VIEWS as item (item.id)}
                <button
                  type="button"
                  class="rounded px-3 py-1 text-sm text-muted-foreground aria-pressed:bg-primary/15 aria-pressed:font-medium aria-pressed:text-foreground"
                  aria-pressed={view === item.id}
                  onclick={() => {
                    view = item.id
                    if (view === 'preview') void look()
                  }}
                >
                  {item.title}
                </button>
              {/each}
            </div>
            {#if view === 'preview'}
              <label for="preview-kind" class="text-sm text-muted-foreground">Filled in from</label>
              <select
                id="preview-kind"
                class="min-w-0 max-w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1"
                bind:value={source}
              >
                <option value="movie">an example movie</option>
                <option value="series">an example episode</option>
                {#if releases.length}
                  <optgroup label="Your drafts">
                    {#each releases as row (row.id)}<option value={row.id}>{title(row)}</option>{/each}
                  </optgroup>
                {/if}
              </select>
            {/if}
          </div>

          {#if view === 'write'}
            <TemplateEditor
              bind:this={editor}
              value={text}
              unknown={preview?.unknown}
              errorLine={preview?.line}
              colors={{
                block: color('block_syntax_color'),
                variable: color('variable_syntax_color'),
                comment: color('comment_syntax_color'),
                warning: color('warning_syntax_color'),
              }}
              label="Text of {open.name}"
              class={full ? 'min-h-40 flex-1' : undefined}
              onchange={write}
              onsave={save}
            />
          {:else}
            {#if preview?.prompts.length}
              <fieldset class="grid gap-3 rounded-md border p-3 sm:grid-cols-2">
                <legend class="px-1 text-sm text-muted-foreground">Asked at each upload</legend>
                {#each preview.prompts as prompt (prompt)}
                  <div class="space-y-1.5">
                    <label for="prompt-{prompt}" class="font-mono text-xs">{prompt}</label>
                    <Input
                      id="prompt-{prompt}"
                      value={prompts[prompt] ?? ''}
                      oninput={(e) => (prompts[prompt] = e.currentTarget.value)}
                    />
                  </div>
                {/each}
              </fieldset>
            {/if}
            <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so the keyboard has to reach it) -->
            <pre
              class={[
                full ? 'min-h-40 flex-1' : 'h-[max(24rem,60vh)]',
                'overflow-auto rounded-md border bg-background p-3 font-mono text-[13px] leading-5',
              ]}
              tabindex="0"
              aria-label="Preview of {open.name}">{preview?.output ?? ''}</pre>
            <p class="text-xs text-muted-foreground">
              {#if !fromDraft}Screenshots are stand-ins, and changes a plugin makes to the NFO are not shown.
              {:else if preview?.waiting}This release is still being worked out…
              {:else if preview?.tracker}
                As {preview.tracker} would get it. Links to screenshots not uploaded yet are stand-ins, and unsaved settings
                are left out.
              {/if}
            </p>
          {/if}

          <div role="status" class="space-y-1 text-sm">
            {#if previewError}<p class="text-destructive">{previewError}</p>{/if}
            {#if preview?.error}
              <p class="text-destructive">
                {preview.line ? `Line ${preview.line}: ` : ''}{preview.error}
              </p>
            {/if}
            {#if preview?.unknown.length}
              <p class="text-warning">
                No such token, so {preview.unknown.length === 1 ? 'it comes' : 'they come'} out empty:
                <span class="font-mono">{preview.unknown.join(', ')}</span>
              </p>
            {/if}
          </div>
        </div>
        <aside
          class={['relative border-t bg-background/40 lg:h-auto lg:border-t-0 lg:border-l', !full && 'h-80']}
          aria-label="Tokens"
        >
          <!-- as tall as the editor beside it, however long the list -->
          <div class="absolute inset-0 flex flex-col"><TokenList {own} {helpers} onpick={insert} /></div>
        </aside>
      </div>
    {/if}
  </SettingsCard>
</div>

{#if open && !full}
  <SettingsCard title="Trackers that use {open.name}" note="A setting of this profile, saved with the others.">
    <div class="grid gap-x-6 gap-y-2 sm:grid-cols-2">
      {#each users as [name, field] (field.path)}
        {const now = $derived(String(valueOf(field, edits) ?? ''))}
        <label class="flex items-center gap-2">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            checked={now === open.name}
            onchange={(e) => assign(field, e.currentTarget.checked)}
          />
          <span class={{ 'font-medium': field.path in edits }}>{name}</span>
          {#if now && now !== open.name}
            <span class="truncate text-xs text-muted-foreground">uses {now}</span>
          {:else if !now}<span class="text-xs text-warning">no template</span>{/if}
        </label>
      {/each}
    </div>
    {#if trackers.length && ready.size < Object.keys(assigned).length}
      <button
        type="button"
        class="mt-3 text-sm text-primary hover:underline"
        aria-expanded={every}
        onclick={() => (every = !every)}
      >
        {every ? 'Hide the ones not set up' : 'Show the ones not set up'}
      </button>
    {/if}
  </SettingsCard>
{/if}

<details class="overflow-clip rounded-lg border bg-card" hidden={full}>
  <summary class="cursor-pointer px-4 py-2.5 font-medium select-none hover:bg-accent">Rendering and colors</summary>
  <div class="divide-y border-t">
    {#each rendering as field (field.path)}<SettingInput {field} bind:edits />{/each}
    <h4 class="bg-muted/50 px-4 py-1.5 text-xs font-medium text-muted-foreground">Colors in the editor</h4>
    {#each COLORS as key (key)}
      {#if fields[key]}<SettingInput field={fields[key]} bind:edits />{/if}
    {/each}
  </div>
</details>

{#if choosing}
  <TemplateCatalog
    taken={list?.templates.map((t) => t.name) ?? []}
    onadded={added}
    onclose={() => (choosing = false)}
  />
{/if}

{#if making}
  <Modal
    title={making === 'new' ? 'New template' : `${making === 'copy' ? 'Copy' : 'Rename'} ${open?.name}`}
    onclose={() => (making = null)}
  >
    <form class="space-y-4 p-4" onsubmit={make}>
      <div class="space-y-1.5">
        <label for="new-template" class="text-sm font-medium">Name</label>
        <!-- svelte-ignore a11y_autofocus (the first field of a dialog) -->
        <Input
          id="new-template"
          required
          autofocus
          aria-describedby={makeError ? 'new-template-error' : undefined}
          bind:value={newName}
        />
      </div>
      {#if making === 'rename'}
        <p class="text-sm text-muted-foreground">Every profile and draft that uses it follows.</p>
      {:else if making === 'new'}
        <fieldset class="space-y-2">
          <legend class="text-sm font-medium">Start from the template for</legend>
          <label class="flex items-center gap-2">
            <input type="radio" class="accent-primary" value="movie" bind:group={newKind} />Movies
          </label>
          <label class="flex items-center gap-2">
            <input type="radio" class="accent-primary" value="series" bind:group={newKind} />Series
          </label>
        </fieldset>
      {/if}
      {#if makeError}<p id="new-template-error" class="text-destructive" role="alert">{makeError}</p>{/if}
      <div class="flex justify-end gap-2">
        <Button variant="ghost" onclick={() => (making = null)}>Cancel</Button>
        <Button type="submit" disabled={busy}>{making === 'rename' ? 'Rename' : 'Create'}</Button>
      </div>
    </form>
  </Modal>
{/if}

{#if deleting && open}
  {const used = $derived(Object.values(assigned).filter((field) => field.value === open?.name).length)}
  <Modal title="Delete {open.name}?" onclose={() => (deleting = false)}>
    <div class="space-y-4 p-4">
      {#if elsewhere.length}
        <p>It is also used by the profile {elsewhere.join(', ')}. Pick another template there first.</p>
      {:else}
        <p>
          {used
            ? `${used} tracker${used === 1 ? ' uses' : 's use'} it here and will upload without an NFO until you pick another.`
            : 'No tracker uses it.'}
          The file is moved to the <span class="font-mono">deleted</span> folder inside the templates folder.
        </p>
      {/if}
      <div class="flex justify-end gap-2">
        <!-- svelte-ignore a11y_autofocus (the safe button of a dialog) -->
        <Button variant="outline" autofocus onclick={() => (deleting = false)}>Keep it</Button>
        {#if !elsewhere.length}<Button variant="destructive" disabled={busy} onclick={remove}>Delete</Button>{/if}
      </div>
    </div>
  </Modal>
{/if}
