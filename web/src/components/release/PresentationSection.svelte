<script lang="ts">
  // Whether it looks right: its names, its screenshots and its notes.
  import type { Release } from '$lib/release.svelte'
  import Names from './Names.svelte'
  import Notes from './Notes.svelte'
  import Screenshots from './Screenshots.svelte'
  import Section from './Section.svelte'

  let { release }: { release: Release } = $props()

  // one that is out already keeps its names and screenshots
  const whole = $derived(!release.view.archive)
  const notes = $derived(release.parts.names.details.notes?.length ?? 0)
  const shots = $derived(release.parts.screenshots)
</script>

<Section id="presentation" title="Presentation" warning={whole && notes ? `${notes} to check` : ''}>
  {#if whole}
    {#if release.parts.names.details.enabled !== undefined || release.needsYou.includes('names')}<Names
        {release}
      />{/if}
    {#if shots.details.enabled !== undefined || release.needsYou.includes('screenshots')}<Screenshots {release} />{/if}
  {/if}
  <Notes {release} />
</Section>
