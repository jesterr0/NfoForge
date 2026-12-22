<script lang="ts">
  // One option an input plugin takes. Always text, as `--plugin-opt NAME=VALUE` gives it: a flag is "yes" or empty.
  import { Input } from '$lib/components/ui/input'
  import type { PluginOption } from '$lib/api'
  import PathInput from './PathInput.svelte'

  let { option, value = $bindable('') }: { option: PluginOption; value: string } = $props()

  const id = $derived(`plugin-option-${option.name}`)
  const describedby = $derived(option.help ? `${id}-help` : undefined)
</script>

<div class="space-y-1.5">
  {#if option.kind === 'flag'}
    <label class="flex items-center gap-2">
      <input
        type="checkbox"
        class="size-4 accent-primary"
        aria-describedby={describedby}
        checked={value === 'yes'}
        onchange={(e) => (value = e.currentTarget.checked ? 'yes' : '')}
      />
      <span>{option.label}</span>
    </label>
  {:else}
    <label for={id} class="text-sm font-medium">{option.label}</label>
    {#if option.kind === 'text'}
      <Input {id} aria-describedby={describedby} bind:value />
    {:else}
      <PathInput {id} pick={option.kind} {describedby} bind:value />
    {/if}
  {/if}
  {#if option.help}<p id={describedby} class="text-sm text-muted-foreground">{option.help}</p>{/if}
</div>
