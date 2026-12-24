<script lang="ts">
  // Copies a text, and says so for a moment.
  import CopyIcon from '@lucide/svelte/icons/copy'
  import { Button } from '$lib/components/ui/button'
  import { copyText } from '$lib/copy'

  let {
    text,
    label,
    of,
    shown,
  }: {
    text: string
    label: string
    /** What it is a copy of, for a screen reader. */
    of: string
    /** Shows the text, and is selected where nothing can be copied. */
    shown: () => HTMLElement | undefined
  } = $props()

  let said = $state('')
  async function copy() {
    said = await copyText(text, shown())
    setTimeout(() => (said = ''), 4000)
  }
</script>

<Button size="sm" variant="outline" aria-label="{label} of {of}" onclick={copy}><CopyIcon />{label}</Button>
<span class="text-sm text-muted-foreground" role="status">{said}</span>
