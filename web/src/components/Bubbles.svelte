<script lang="ts">
  // Stands in for the two things a browser draws over the page in its own style: the tooltip of a `title`, and the
  // message at a field that is not filled in as it should be. One popover does both, as only one shows at a time; it is
  // in the top layer, so also over a dialog.
  type Shown = { at: HTMLElement; text: string; kind: 'hint' | 'problem' }

  const id = $props.id()
  const WAIT = 400 // as long as the other tooltips take
  let bubble: HTMLElement
  let shown = $state<Shown | null>(null)
  let wait: ReturnType<typeof setTimeout> | undefined
  let titled: HTMLElement | null = null
  let reported = false

  function show(next: Shown) {
    clear()
    shown = next
    if (next.kind === 'problem') {
      next.at.setAttribute('aria-invalid', 'true')
      next.at.setAttribute('aria-errormessage', id)
    }
    bubble.showPopover()
    requestAnimationFrame(place)
  }

  function clear() {
    clearTimeout(wait)
    if (!shown) return
    if (shown.kind === 'problem') {
      shown.at.removeAttribute('aria-invalid')
      shown.at.removeAttribute('aria-errormessage')
    }
    shown = null
    bubble.hidePopover()
  }

  /** Below the field, or above what is hovered; the other way round where there is no room. */
  function place() {
    if (!shown) return
    const at = shown.at.getBoundingClientRect()
    const { offsetWidth: width, offsetHeight: height } = bubble
    const below = at.bottom + 6
    const above = at.top - height - 6
    const fits = below + height <= innerHeight
    const top = shown.kind === 'problem' ? (fits ? below : above) : above >= 0 ? above : below
    const left = shown.kind === 'problem' ? at.left : at.left + at.width / 2 - width / 2
    bubble.style.top = `${Math.max(4, top)}px`
    bubble.style.left = `${Math.min(Math.max(4, left), innerWidth - width - 4)}px`
  }

  /** The browser reads the title off the element, so it is taken away for as long as the pointer is there. */
  function giveBack() {
    if (titled?.dataset.title !== undefined) {
      // unless the page has given it another since
      if (!titled.title) titled.title = titled.dataset.title
      delete titled.dataset.title
    }
    titled = null
  }

  function over(target: EventTarget | null, touch = false) {
    if (target instanceof Node && bubble.contains(target)) return
    const at = target instanceof Element ? target.closest<HTMLElement>('[title], [data-title]') : null
    if (at === titled) return
    giveBack()
    if (shown?.kind === 'hint') clear()
    else clearTimeout(wait)
    if (!at?.title || touch) return
    titled = at
    const text = at.title
    at.dataset.title = text
    at.removeAttribute('title')
    wait = setTimeout(() => {
      if (at.isConnected && shown?.kind !== 'problem') show({ at, text, kind: 'hint' })
    }, WAIT)
  }

  // the browser says so of every field; the first is shown and gets the focus, as the browser would have done
  function oninvalid(e: Event) {
    e.preventDefault()
    if (reported) return
    const field = e.target as HTMLInputElement
    reported = true
    setTimeout(() => (reported = false))
    field.focus()
    field.scrollIntoView({ block: 'nearest' })
    show({ at: field, text: field.validationMessage, kind: 'problem' })
  }

  $effect(() => {
    // these do not bubble, or have to come before the page's own
    const capture = { capture: true }
    const leave = (e: Event) => shown?.at === e.target && clear()
    document.addEventListener('invalid', oninvalid, capture)
    document.addEventListener('input', leave, capture)
    document.addEventListener('blur', leave, capture)
    document.addEventListener('scroll', place, { capture: true, passive: true })
    return () => {
      document.removeEventListener('invalid', oninvalid, capture)
      document.removeEventListener('input', leave, capture)
      document.removeEventListener('blur', leave, capture)
      document.removeEventListener('scroll', place, capture)
    }
  })
</script>

<svelte:document
  onpointerover={(e) => over(e.target, e.pointerType === 'touch')}
  onpointerleave={() => over(null)}
  onpointerdown={() => shown?.kind === 'hint' && clear()}
  onfocusin={(e) => e.target instanceof Element && e.target.matches(':focus-visible') && over(e.target)}
  onfocusout={() => over(null)}
  onkeydown={(e) => e.key === 'Escape' && clear()}
/>
<svelte:window onresize={place} />

<div
  bind:this={bubble}
  {id}
  popover="manual"
  role="tooltip"
  class={[
    'fixed inset-auto m-0 w-max max-w-xs rounded-md px-3 py-1.5 text-xs wrap-anywhere whitespace-pre-line shadow-md',
    shown?.kind === 'problem'
      ? 'border border-destructive bg-popover text-destructive'
      : 'bg-foreground text-background',
  ]}
>
  {shown?.text}
</div>
