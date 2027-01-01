<script lang="ts">
  // What an upload to one tracker says of itself: live or draft, promo, anonymous and so on. For this release only; the
  // profile has what the next one starts with.
  import { Input } from '$lib/components/ui/input'
  import type { UploadOption, UploadOptionValue } from '$lib/api'
  import { checksClass, selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'

  let { release, name, label }: { release: Release; name: string; label: string } = $props()

  const uid = $props.id()
  const options = $derived(release.uploadOptions(name))
  const fields = $derived(options.filter((option) => option.kind !== 'bool'))
  const switches = $derived(options.filter((option) => option.kind === 'bool'))

  const words = (option: UploadOption, value: UploadOptionValue) =>
    option.kind === 'bool'
      ? value
        ? 'on'
        : 'off'
      : (option.choices?.find((choice) => choice.value === value)?.label ?? String(value))
</script>

{#snippet changed(option: (typeof options)[number])}
  {#if option.value !== option.own}
    <span class="text-xs text-primary">changed, {words(option, option.own)} in Settings</span>
  {/if}
{/snippet}

{#if options.length}
  <div class="space-y-3" role="group" aria-label="Upload options for {label}">
    {#if fields.length}
      <div class="grid gap-3 sm:grid-cols-2">
        {#each fields as option (option.key)}
          <div>
            <div class="mb-1 flex flex-wrap items-baseline gap-x-2">
              <label for="{uid}-{option.key}" class="text-sm text-muted-foreground">{option.label}</label>
              {@render changed(option)}
            </div>
            {#if option.choices}
              <select
                id="{uid}-{option.key}"
                class={selectClass}
                value={option.value}
                onchange={(e) => release.setUploadOption(name, option.key, e.currentTarget.value)}
              >
                {#each option.choices as choice (choice.value)}
                  <option value={choice.value}>{choice.label}</option>
                {/each}
              </select>
            {:else}
              <Input
                id="{uid}-{option.key}"
                class="max-w-32"
                type="number"
                min="0"
                max="100"
                step="1"
                value={String(option.value)}
                onchange={(e) => {
                  if (e.currentTarget.value && e.currentTarget.checkValidity())
                    release.setUploadOption(name, option.key, Number(e.currentTarget.value))
                  else e.currentTarget.value = String(option.value)
                }}
              />
            {/if}
          </div>
        {/each}
      </div>
    {/if}
    {#if switches.length}
      <div class={checksClass}>
        {#each switches as option (option.key)}
          <div>
            <label class="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                class="size-4 accent-primary"
                checked={option.value === true}
                onchange={(e) => release.setUploadOption(name, option.key, e.currentTarget.checked)}
              />
              <span>{option.label}</span>
            </label>
            {@render changed(option)}
          </div>
        {/each}
      </div>
    {/if}
  </div>
{/if}
