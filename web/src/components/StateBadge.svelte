<script lang="ts">
  // A saved job's or a run's state, as a word with a color.
  import { Badge } from '$lib/components/ui/badge'

  let { state }: { state: string } = $props()

  const words: Record<string, string> = {
    waiting_for_input: 'has a question',
    complete: 'finished',
    queued: 'next to upload',
  }
  const colors: Record<string, string> = {
    waiting_for_input: 'bg-warning/15 text-warning',
    waiting: 'bg-warning/15 text-warning',
    failed: 'bg-destructive/15 text-destructive',
    complete: 'bg-success/15 text-success',
    approved: 'bg-success/15 text-success',
    ready: 'bg-success/15 text-success',
    'needs you': 'bg-warning/15 text-warning',
    working: 'bg-info/15 text-info',
    queued: 'bg-info/15 text-info',
    uploading: 'bg-info/15 text-info',
    running: 'bg-info/15 text-info',
  }
</script>

<Badge variant="secondary" class={colors[state] ?? ''}>{words[state] ?? state.replaceAll('_', ' ')}</Badge>
