<script lang="ts">
  // One profile setting. Writes into `edits` only when it differs from what the profile holds, so `edits` is always
  // exactly what Save would send.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { SettingField } from '$lib/api'

  let { field, edits = $bindable() }: { field: SettingField; edits: Record<string, unknown> } = $props()

  const id = $derived(`setting-${field.path}`)
  const edited = $derived(field.path in edits)
  const current = $derived(edited ? edits[field.path] : field.value)

  function put(value: unknown) {
    if (field.kind !== 'secret' && value === field.value) delete edits[field.path]
    else edits[field.path] = value
  }

  // a number that does not parse is kept as typed: the server names the setting and what it wants
  function putNumber(raw: string) {
    const parsed = Number(raw)
    put(raw.trim() === '' || Number.isNaN(parsed) ? raw : parsed)
  }

  function putSecret(raw: string) {
    if (raw === '') delete edits[field.path]
    else edits[field.path] = raw
  }
</script>

{#if field.kind === 'bool'}
  <label class="flex items-center gap-2 py-1">
    <input
      type="checkbox"
      class="size-4 accent-primary"
      checked={Boolean(current)}
      onchange={(e) => put(e.currentTarget.checked)}
    />
    <span class={{ 'font-medium': edited }}>{field.label}</span>
  </label>
{:else}
  <div class="space-y-1.5">
    <label for={id} class={['text-sm', edited ? 'font-medium' : 'text-muted-foreground']}>
      {field.label}{edited ? ' •' : ''}
    </label>
    {#if field.kind === 'choice'}
      <select
        {id}
        class="block w-full rounded-md border bg-background px-2 py-1.5"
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
        type="number"
        step={field.kind === 'float' ? 'any' : '1'}
        value={current === null || current === undefined ? '' : String(current)}
        oninput={(e) => putNumber(e.currentTarget.value)}
      />
    {:else if field.kind === 'secret'}
      <div class="flex gap-2">
        <Input
          {id}
          type="password"
          autocomplete="off"
          placeholder={edited && edits[field.path] === ''
            ? 'Will be cleared on save'
            : field.set
              ? 'Set. Type to replace it'
              : 'Not set'}
          value={edited ? String(edits[field.path]) : ''}
          oninput={(e) => putSecret(e.currentTarget.value)}
        />
        {#if field.set && !edited}
          <Button variant="ghost" size="sm" onclick={() => (edits[field.path] = '')}>Clear</Button>
        {:else if edited}
          <Button variant="ghost" size="sm" onclick={() => delete edits[field.path]}>Undo</Button>
        {/if}
      </div>
    {:else if field.kind === 'json'}
      <textarea
        {id}
        class="block w-full rounded-md border bg-background px-2 py-1.5 font-mono text-sm"
        rows={Math.min(12, Math.max(2, String(current).split('\n').length))}
        spellcheck="false"
        value={String(current ?? '')}
        oninput={(e) => put(e.currentTarget.value)}></textarea>
      <p class="text-xs text-muted-foreground">JSON</p>
    {:else}
      <Input {id} value={String(current ?? '')} oninput={(e) => put(e.currentTarget.value)} />
    {/if}
  </div>
{/if}
