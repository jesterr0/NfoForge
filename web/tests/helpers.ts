import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

export type Record = {
  media: string
  uploads: { release: string; trackers: string[]; nfos: { [tracker: string]: string } }[]
  notices: { event: string; release: string; text: string }[]
}

/** What the pretend trackers and webhook were sent. */
export async function record(page: Page): Promise<Record> {
  return (await page.request.get('/api/tests/record')).json()
}

export async function sentTo(page: Page, release: string): Promise<string[][]> {
  return (await record(page)).uploads.filter((u) => u.release.startsWith(release)).map((u) => u.trackers)
}

export async function fileOf(page: Page, release: string): Promise<string> {
  const { media } = await record(page)
  return `${media}${media.includes('\\') ? '\\' : '/'}${release}.2024.1080p.BluRay.x264-GRP.mkv`
}

/** Starts a release from the Upload page; its own page is open after. */
export async function start(page: Page, release: string): Promise<void> {
  await startAt(page, await fileOf(page, release))
}

export async function startAt(page: Page, path: string): Promise<void> {
  await page.goto('/#/upload')
  await page.getByLabel('Release', { exact: true }).fill(path)
  await page.getByRole('button', { name: 'Start', exact: true }).click()
  await expect(page).toHaveURL(/#\/releases\/.+/)
}

export const ready = (page: Page) =>
  expect(page.locator('#upload-plan')).toContainText('Ready to upload', { timeout: 30_000 })

/** The last look at a release, which its Upload button opens. */
export const finalCheck = (page: Page) => page.getByRole('dialog', { name: 'Check before upload' })

/** Says yes to it. */
export const confirmUpload = (page: Page) =>
  finalCheck(page)
    .getByRole('button', { name: /^(Upload to|Make files for)/ })
    .click()

/** Release, Presentation or Trackers. */
export const section = (page: Page, title: string) => page.getByRole('region', { name: title, exact: true })

/** Where a release's page says what goes on and asks. */
export const now = (page: Page) => page.getByRole('group', { name: 'Now', exact: true })

/** A folded line of a release's page, opened. */
export async function fold(page: Page, title: string) {
  const line = page.getByRole('group', { name: title, exact: true })
  const button = line.getByRole('heading', { level: 4 }).getByRole('button')
  if ((await button.getAttribute('aria-expanded')) !== 'true') await button.click()
  return line
}

/** What is about one tracker, with its NFO and options open. */
export async function trackerRow(page: Page, name: string) {
  const row = section(page, 'Trackers')
    .getByRole('list', { name: 'Goes to' })
    .getByRole('listitem')
    .filter({
      has: page.getByRole('button', { name: `NFO and options of ${name}` }),
    })
  const more = row.getByRole('button', { name: `NFO and options of ${name}` })
  if ((await more.getAttribute('aria-expanded')) !== 'true') await more.click()
  return row
}

/** The accessibility check, once every fade is over: halfway through one, a button has neither of its colors. */
export async function settledAxe(page: Page): Promise<AxeBuilder> {
  // looked at again and again, as the `finished` of a fade does not always resolve. Not what never ends (a spinner) or
  // follows the scrolling, nor the width of a progress bar, which keeps growing
  await page.waitForFunction(() =>
    document.getAnimations().every(({ effect, playState, timeline }) => {
      if (!(effect instanceof KeyframeEffect) || playState !== 'running' || timeline !== document.timeline) return true
      if (effect.getComputedTiming().endTime === Infinity) return true
      return !effect.getKeyframes().some((frame) => Object.keys(frame).some((name) => /color|opacity/i.test(name)))
    }),
  )
  return new AxeBuilder({ page })
}
