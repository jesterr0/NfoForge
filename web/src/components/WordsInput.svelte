<script lang="ts">
  // A list of names, typed or pasted as text. What is typed stays as it is until the list changes from outside.
  let {
    id,
    value,
    describedby,
    onchange,
  }: { id: string; value: string[]; describedby?: string; onchange: (value: string[]) => void } = $props()

  const names = (text: string) => [...new Set(text.split(/[\s,;]+/).filter(Boolean))]
  const same = (a: string[], b: string[]) => a.length === b.length && a.every((name, i) => name === b[i])

  let typed = $state('')
  const text = $derived(same(names(typed), value) ? typed : value.join(', '))
</script>

<textarea
  {id}
  aria-describedby={describedby}
  rows="1"
  spellcheck="false"
  autocapitalize="off"
  placeholder="None"
  class="block field-sizing-content max-h-[10lh] min-h-9 w-full resize-y rounded-md border border-input bg-transparent px-2.5 py-1.5 dark:bg-input/30"
  value={text}
  oninput={(e) => {
    typed = e.currentTarget.value
    onchange(names(typed))
  }}></textarea>
