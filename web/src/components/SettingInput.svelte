<script lang="ts">
  // One profile setting: its name and what it does on the left, its input on the right (one above the other when it
  // needs the width). A checkbox comes before its name, as everywhere else. Writes into `edits` only when it differs from what the profile holds, so `edits` is always
  // exactly what Save would send.
  import { Input } from '$lib/components/ui/input'
  import type { Rule, SettingField, Site, UserToken } from '$lib/api'
  import LibrariesInput from './LibrariesInput.svelte'
  import OrderInput from './OrderInput.svelte'
  import PathInput from './PathInput.svelte'
  import RulesInput from './RulesInput.svelte'
  import SecretInput from './SecretInput.svelte'
  import SitesInput from './SitesInput.svelte'
  import UserTokensInput from './UserTokensInput.svelte'
  import WordsInput from './WordsInput.svelte'

  let { field, edits = $bindable() }: { field: SettingField; edits: Record<string, unknown> } = $props()

  const id = $derived(`setting-${field.path}`)
  const describedby = $derived(field.help ? `${id}-help` : undefined)
  const edited = $derived(field.path in edits)
  const current = $derived(edited ? edits[field.path] : field.value)
  // a list of its own has no one input for its name to point at
  const list = $derived(['order', 'rules', 'tokens', 'sites'].includes(field.kind))
  const wide = $derived(
    list ||
      field.kind === 'json' ||
      Boolean(field.browse) ||
      (field.kind === 'text' && String(field.value).length > 60),
  )

  function put(value: unknown) {
    if (JSON.stringify(value) === JSON.stringify(field.value)) delete edits[field.path]
    else edits[field.path] = value
  }

  // a number that does not parse is kept as typed: the server names the setting and what it wants
  function putNumber(raw: string) {
    const parsed = Number(raw)
    put(raw.trim() === '' || Number.isNaN(parsed) ? raw : parsed)
  }

  function putSecret(typed: string | undefined) {
    if (typed === undefined) delete edits[field.path]
    else edits[field.path] = typed
  }
</script>

{#snippet name()}
  <div class="min-w-0">
    <svelte:element this={list ? 'p' : 'label'} for={list ? undefined : id} class={['block', edited && 'font-medium']}>
      {field.label}{#if edited}<span class="sr-only">, changed</span>{/if}
    </svelte:element>
    {#if field.help}<p id={describedby} class="mt-0.5 text-xs text-muted-foreground">{field.help}</p>{/if}
  </div>
{/snippet}

{#snippet input()}
  <div class="min-w-0">
    {#if field.kind === 'order'}
      <OrderInput value={current as string[]} label={field.label} onchange={put} />
    {:else if field.kind === 'words'}
      <WordsInput {id} value={current as string[]} {describedby} onchange={put} />
    {:else if field.kind === 'rules'}
      <RulesInput value={current as Rule[]} initial={field.default as Rule[]} label={field.label} onchange={put} />
    {:else if field.kind === 'tokens'}
      <UserTokensInput value={current as UserToken[]} onchange={put} />
    {:else if field.path === 'libraries.instances'}
      <LibrariesInput value={current as Site[]} onchange={put} />
    {:else if field.path === 'enc0re.instances'}
      <LibrariesInput enc0re value={current as Site[]} onchange={put} />
    {:else if field.kind === 'sites'}
      <SitesInput version={field.path.endsWith('v3') ? 'V3' : 'V4'} value={current as Site[]} onchange={put} />
    {:else if field.kind === 'choice'}
      <select
        {id}
        aria-describedby={describedby}
        class="block w-full max-w-sm rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
        value={current ?? ''}
        onchange={(e) => put(e.currentTarget.value)}
      >
        {#if current === null}<option value="" disabled>Not a valid choice: pick one</option>{/if}
        {#each field.choices ?? [] as choice (choice.value)}
          <option value={choice.value}>{choice.label}</option>
        {/each}
      </select>
    {:else if field.kind === 'integer' || field.kind === 'float'}
      <Input
        {id}
        class="max-w-32"
        aria-describedby={describedby}
        type="number"
        step={field.kind === 'float' ? 'any' : '1'}
        value={current === null || current === undefined ? '' : String(current)}
        oninput={(e) => putNumber(e.currentTarget.value)}
      />
    {:else if field.kind === 'color'}
      <div class="flex items-center gap-2">
        <!-- the picker has no transparency; the text beside it takes any -->
        <input
          type="color"
          class="h-8 w-10 shrink-0 cursor-pointer rounded-md border bg-background p-0.5"
          aria-label="Pick {field.label}"
          value={String(current).slice(0, 7)}
          oninput={(e) => put(e.currentTarget.value)}
        />
        <Input
          {id}
          class="max-w-32 font-mono"
          aria-describedby={describedby}
          value={String(current ?? '')}
          oninput={(e) => put(e.currentTarget.value)}
        />
      </div>
    {:else if field.kind === 'secret'}
      <SecretInput
        {id}
        {describedby}
        set={Boolean(field.set)}
        value={edited ? String(edits[field.path]) : undefined}
        onchange={putSecret}
      />
    {:else if field.kind === 'json'}
      <textarea
        {id}
        aria-describedby={describedby}
        class="block w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5 font-mono text-sm"
        rows={Math.min(12, Math.max(2, String(current).split('\n').length))}
        spellcheck="false"
        value={String(current ?? '')}
        oninput={(e) => put(e.currentTarget.value)}></textarea>
      <p class="text-xs text-muted-foreground">JSON</p>
    {:else if field.browse}
      <PathInput
        {id}
        pick={field.browse}
        {describedby}
        placeholder={field.found ? `Found: ${field.found}` : ''}
        bind:value={() => String(current ?? ''), put}
      />
    {:else}
      <Input
        {id}
        aria-describedby={describedby}
        value={String(current ?? '')}
        oninput={(e) => put(e.currentTarget.value)}
      />
    {/if}
  </div>
{/snippet}

{#if field.kind === 'bool'}
  <div class={['flex items-start gap-2 px-4 py-3', edited && 'shadow-[inset_2px_0_0_var(--primary)]']}>
    <input
      {id}
      type="checkbox"
      class="mt-0.5 size-4 shrink-0 accent-primary"
      aria-describedby={describedby}
      checked={Boolean(current)}
      onchange={(e) => put(e.currentTarget.checked)}
    />
    {@render name()}
  </div>
{:else}
  <div
    class={[
      'grid gap-x-8 gap-y-2 px-4 py-3',
      !wide && 'sm:grid-cols-2 sm:items-center',
      edited && 'shadow-[inset_2px_0_0_var(--primary)]',
    ]}
  >
    {@render name()}
    {@render input()}
  </div>
{/if}
