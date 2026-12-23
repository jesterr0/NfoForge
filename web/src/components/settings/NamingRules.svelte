<script lang="ts">
  // What every name shares: the title clean-up rules, tried out on a title, and how HDR is written.
  import { untrack } from 'svelte'
  import { Input } from '$lib/components/ui/input'
  import type { Rule, SettingField } from '$lib/api'
  import { ExampleNames } from '$lib/examples.svelte'
  import { fieldsOf, valueOf, type SectionProps } from '$lib/form'
  import RulesInput from '../RulesInput.svelte'
  import SettingsCard from '../SettingsCard.svelte'

  let { profile, group, edits = $bindable() }: SectionProps = $props()

  const rules = $derived(group.fields.find((f) => f.kind === 'rules'))
  const under = (key: string) => fieldsOf(group).filter((f) => f.path.includes(`.${key}.`))
  const resolutions = $derived(under('resolutions'))
  const types = $derived(under('hdr_types'))
  const written = $derived(new Map(under('custom_strings').map((f) => [f.key, f])))

  let title = $state("Amélie & the Collector's Cut: Part 2")
  const examples = new ExampleNames()
  $effect(() => {
    const changes = $state.snapshot(edits)
    const tried = title
    return untrack(() => examples.ask(profile, changes, tried))
  })
  // the server names the rule it refuses
  const wrong = $derived(Number(/, rule (\d+):/.exec(examples.error)?.[1]) || null)

  function put(field: SettingField, value: unknown) {
    if (JSON.stringify(value) === JSON.stringify(field.value)) delete edits[field.path]
    else edits[field.path] = value
  }
</script>

{#snippet cleanNote()}
  Turn a title from TMDB into <code class="font-mono">{'{title_clean}'}</code>. Each rule finds a regular expression and
  replaces it, top to bottom.
{/snippet}
{#snippet rangeNote()}
  What <code class="font-mono">{'{video_dynamic_range}'}</code> writes, and when.
{/snippet}
{#snippet box(field: SettingField, label: string, hidden = false)}
  <label class="flex items-center gap-2">
    <input
      type="checkbox"
      class="size-4 accent-primary"
      checked={Boolean(valueOf(field, edits))}
      onchange={(e) => put(field, e.currentTarget.checked)}
    />
    <span class={hidden ? 'sr-only' : ''}>{label}</span>
  </label>
{/snippet}

{#if rules}
  <SettingsCard title="Title clean-up" note={cleanNote}>
    <RulesInput
      value={valueOf(rules, edits) as Rule[]}
      initial={rules.default as Rule[]}
      label="Title clean-up rules"
      {wrong}
      onchange={(value) => put(rules, value)}
    />
    <div class="mt-4 grid gap-x-4 gap-y-2 border-t pt-4 sm:grid-cols-2">
      <div class="space-y-1.5">
        <label for="try-title" class="text-sm text-muted-foreground">Try them on a title</label>
        <Input id="try-title" bind:value={title} />
      </div>
      <div class="space-y-1.5">
        <p class="text-sm text-muted-foreground">Comes out as</p>
        <p class="min-h-8 rounded-md bg-muted/60 px-2.5 py-1.5 wrap-anywhere" role="status">
          {#if examples.error}<span class="text-destructive">{examples.error}</span>
          {:else}{examples.found?.clean_title ?? ''}{/if}
        </p>
      </div>
    </div>
  </SettingsCard>
{/if}

<SettingsCard title="HDR and SDR in names" note={rangeNote}>
  <fieldset class="flex flex-wrap items-center gap-x-6 gap-y-2">
    <legend class="float-left mr-6 text-muted-foreground">Write it at</legend>
    {#each resolutions as field (field.path)}{@render box(field, field.key)}{/each}
  </fieldset>
  <table class="mt-4 w-full max-w-md">
    <thead class="text-left text-xs text-muted-foreground">
      <tr class="border-b">
        <th class="py-1.5 pr-4 font-medium" scope="col">Range</th>
        <th class="py-1.5 pr-4 font-medium" scope="col">Write it</th>
        <th class="py-1.5 font-medium" scope="col">As</th>
      </tr>
    </thead>
    <tbody class="divide-y">
      {#each types as field (field.path)}
        {const text = $derived(written.get(field.key))}
        <tr>
          <th class="py-1.5 pr-4 text-left font-normal" scope="row">{field.key}</th>
          <td class="py-1.5 pr-4">{@render box(field, `Write ${field.key}`, true)}</td>
          <td class="py-1.5">
            {#if text}
              <Input
                aria-label="{field.key} is written as"
                placeholder={field.key}
                value={String(valueOf(text, edits) ?? '')}
                oninput={(e) => put(text, e.currentTarget.value)}
              />
            {/if}
          </td>
        </tr>
      {/each}
    </tbody>
  </table>
</SettingsCard>
