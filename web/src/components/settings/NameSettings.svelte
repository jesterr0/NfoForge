<script lang="ts">
  // Movies or series: whether files are renamed, what they and their titles are called, and what is read from the name
  // they came with. Each name shows what it makes of an example release, unsaved changes included.
  import { untrack } from 'svelte'
  import type { SettingField, UserToken } from '$lib/api'
  import { ExampleNames } from '$lib/examples.svelte'
  import { byKey, valueOf, type SectionProps } from '$lib/form'
  import SettingInput from '../SettingInput.svelte'
  import SettingsCard from '../SettingsCard.svelte'
  import TokenField from '../TokenField.svelte'

  let { profile, group, edits = $bindable(), own = [] }: SectionProps & { own?: UserToken[] } = $props()

  const fields = $derived(byKey(group))
  const series = $derived(group.path === 'series_management')
  const pre = $derived(series ? 'tvr_' : 'mvr_')

  const examples = new ExampleNames()
  $effect(() => {
    const changes = $state.snapshot(edits)
    return untrack(() => examples.ask(profile, changes))
  })

  const FORMATS = [
    { id: 'standard', title: 'Standard', about: 'Season and episode numbers: S01E01.' },
    { id: 'daily', title: 'Daily', about: 'Shows known by their air date, such as talk shows.' },
    { id: 'anime', title: 'Anime', about: 'Absolute episode numbers beside the season and episode.' },
    { id: 'dvd', title: 'DVD', about: 'Episodes in the order of the DVD release.' },
  ]
  let format = $state('standard')
  let tablist = $state<HTMLElement>()
  const changedIn = (id: string) => [`tvr_${id}_episode_token`, `tvr_${id}_title_token`].some((key) => has(key))
  const has = (key: string) => Boolean(fields[key] && fields[key].path in edits)

  function onkeydown(e: KeyboardEvent) {
    const at = FORMATS.findIndex((f) => f.id === format)
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: FORMATS.length - 1 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    const next = (to + FORMATS.length) % FORMATS.length
    format = FORMATS[next].id
    const tab = tablist?.children[next] as HTMLElement | undefined
    tab?.focus()
  }

  const claims = $derived(Object.values(fields).filter((f) => f.key.startsWith(`${pre}parse_claim_`)))
  const master = $derived(fields[`${pre}parse_claims`])
  function toggle(field: SettingField, on: boolean) {
    if (on === field.value) delete edits[field.path]
    else edits[field.path] = on
  }
</script>

{#snippet check(field: SettingField, disabled = false)}
  <label class={['flex items-center gap-2', disabled && 'opacity-60']}>
    <input
      type="checkbox"
      class="size-4 accent-primary"
      {disabled}
      checked={Boolean(valueOf(field, edits))}
      onchange={(e) => toggle(field, e.currentTarget.checked)}
    />
    <span class={{ 'font-medium': field.path in edits }}>{field.label}</span>
  </label>
{/snippet}

{#snippet name(key: string)}
  {#if fields[key]}
    <TokenField field={fields[key]} bind:edits {own} example={examples.found?.names[fields[key].path]} />
  {/if}
{/snippet}

{#snippet about()}
  {#if examples.error}
    <span class="text-destructive" role="alert">No example: {examples.error}</span>
  {:else if examples.found}
    Examples are made from <span class="wrap-anywhere">{examples.found.files[group.path]}</span>
  {:else}Examples are on their way…{/if}
{/snippet}

<SettingsCard title="Renaming" flush>
  <div class="divide-y">
    {#each [`${pre}enabled`, 'tvr_multi_episode_style', `${pre}colon_replace_filename`, `${pre}colon_replace_title`] as key (key)}
      {#if fields[key]}<SettingInput field={fields[key]} bind:edits />{/if}
    {/each}
  </div>
</SettingsCard>

{#if series}
  <SettingsCard title="Episode names" note={about}>
    <div
      bind:this={tablist}
      class="mb-4 flex overflow-x-auto border-b [scrollbar-width:none]"
      role="tablist"
      aria-label="Episode format"
      tabindex="-1"
      {onkeydown}
    >
      {#each FORMATS as item (item.id)}
        <button
          type="button"
          role="tab"
          id="format-{item.id}"
          class="relative flex-none px-3 py-2 text-muted-foreground hover:text-foreground aria-selected:text-foreground aria-selected:after:absolute aria-selected:after:inset-x-0 aria-selected:after:bottom-0 aria-selected:after:border-b-2 aria-selected:after:border-primary"
          aria-selected={format === item.id}
          tabindex={format === item.id ? 0 : -1}
          onclick={() => (format = item.id)}
        >
          {item.title}{#if changedIn(item.id)}<span class="text-primary" aria-hidden="true">&nbsp;•</span><span
              class="sr-only"
            >
              , changed
            </span>{/if}
        </button>
      {/each}
    </div>
    {#each FORMATS as item (item.id)}
      <div role="tabpanel" aria-labelledby="format-{item.id}" hidden={format !== item.id}>
        <div class="space-y-5">
          <p class="text-sm text-muted-foreground">{item.about}</p>
          {@render name(`tvr_${item.id}_episode_token`)}
          {@render name(`tvr_${item.id}_title_token`)}
        </div>
      </div>
    {/each}
  </SettingsCard>
  <SettingsCard title="Season packs" note="The folders of a whole season, or several.">
    <div class="space-y-5">
      {@render name('tvr_season_folder_token')}
      {@render name('tvr_season_subfolder_token')}
    </div>
  </SettingsCard>
{:else}
  <SettingsCard title="Movie names" note={about}>
    <div class="space-y-5">
      {@render name('mvr_token')}
      {@render name('mvr_title_token')}
    </div>
  </SettingsCard>
{/if}

{#if master}
  <SettingsCard title="Read from the file name" note={master.help}>
    <div class="space-y-3">
      {@render check(master)}
      <div class="grid gap-2 border-l pl-4 sm:grid-cols-2 lg:grid-cols-3">
        {#each claims as field (field.path)}{@render check(field, !valueOf(master, edits))}{/each}
      </div>
    </div>
  </SettingsCard>
{/if}

{#if fields.bluray_name_token}
  <SettingsCard title="Full discs" note="A Blu-ray or DVD folder, or its .iso. Files inside a disc are never renamed.">
    <div class="space-y-5">
      {@render check(fields.rename_root_folder)}
      {@render name('bluray_name_token')}
      {@render name('dvd_name_token')}
    </div>
  </SettingsCard>
{/if}
