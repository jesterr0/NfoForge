/** Goes to a part of the page, for a link in it: the address is the router's, so it cannot be an ordinary one. */
export function jump(id: string): void {
  const element = document.getElementById(id)
  // a folded line is opened, since what it holds is what was asked for
  if (element?.getAttribute('aria-expanded') === 'false') element.click()
  element?.scrollIntoView({ block: 'start' })
  element?.focus({ preventScroll: true })
}
