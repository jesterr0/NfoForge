<script lang="ts">
  // A credential: never shown, only whether it is filled in. Undefined means leave it as it is, '' means clear it.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'

  let {
    id,
    set,
    value,
    describedby,
    onchange,
  }: {
    id: string
    set: boolean
    value: string | undefined
    describedby?: string
    onchange: (value: string | undefined) => void
  } = $props()
</script>

<div class="flex gap-2">
  <Input
    {id}
    aria-describedby={describedby}
    type="password"
    autocomplete="off"
    placeholder={value === '' ? 'Will be cleared on save' : set ? 'Set. Type to replace it' : 'Not set'}
    value={value ?? ''}
    oninput={(e) => onchange(e.currentTarget.value === '' ? undefined : e.currentTarget.value)}
  />
  {#if set && value === undefined}
    <Button variant="ghost" size="sm" onclick={() => onchange('')}>Clear</Button>
  {:else if value !== undefined}
    <Button variant="ghost" size="sm" onclick={() => onchange(undefined)}>Undo</Button>
  {/if}
</div>
