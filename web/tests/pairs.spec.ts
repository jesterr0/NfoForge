import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { fold, ready, start } from './helpers.ts'

const NAMES = ['Single Track', 'Resolution Matches Source', 'Bitrate', 'Track Count', 'Encode Spec']

function pair(number: number, change: object = {}) {
  const title = `S01E${String(number).padStart(2, '0')}`
  return {
    title,
    source: `Show.${title}.1080p.BluRay.REMUX.AVC.DTS-HD.MA.5.1-GRP.mkv`,
    encode: `Show.${title}.1080p.BluRay.x264-GRP.mkv`,
    lengths: [2580, 2580],
    facts: [
      { label: 'Length', source: '43:00', encode: '43:00', match: true },
      { label: 'Frames', source: '61,858', encode: '61,858', match: true },
      { label: 'Picture', source: '1920×1080', encode: '1920×804', match: null },
      { label: 'Size', source: '9.31 GiB', encode: '3.12 GiB', match: null },
    ],
    problems: [],
    notes: [],
    frames: true,
    fix: { id: `plugin:some-plugin:source:${title}`, path: `/sources/${title}.mkv`, given: false },
    checks: NAMES.map((name, i) => ({ group: i < 3 ? 'Video' : 'Audio', name, state: 'pass', message: '' })),
    ...change,
  }
}

const wrong = pair(3, {
  source: 'Show.S01E04.1080p.BluRay.REMUX.AVC.DTS-HD.MA.5.1-GRP.mkv',
  lengths: [2700, 2580],
  facts: [
    { label: 'Length', source: '45:00', encode: '43:00', match: false },
    { label: 'Frames', source: '64,735', encode: '61,858 (2,877 fewer)', match: false },
  ],
  problems: ['The episode numbers differ: source S01E04, encode S01E03, work folder S01E03'],
})

const question = {
  id: 'plugin:some-plugin:checks',
  kind: 'plugin',
  prompt: 'The quality checks passed for 4 files. Continue with this release?',
  shape: 'confirm',
  hint: '',
  options: [],
  default: true,
  listing: ['only for a terminal'],
  pairs: [pair(1), pair(2), wrong, pair(4)],
  move: { folder: '/encodes/Show.S01', files: 4, bytes: 12 * 2 ** 30, free: 9 * 2 ** 30, copies: true },
}

for (const colorScheme of ['light', 'dark'] as const) {
  test(`each encode is beside its source, with its checks folded, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' })
    await start(page, 'Start')
    await ready(page)
    // the real draft, asking what an input plugin would
    await page.route(/\/drafts\/[^/?]+$/, async (route) => {
      if (route.request().method() !== 'GET') return route.continue()
      const response = await route.fetch()
      const draft = await response.json()
      Object.assign(draft.parts.input, { state: 'needs_input', question })
      await route.fulfill({ response, json: draft })
    })
    await page.reload()

    const list = page.getByRole('list', { name: 'Encodes and their sources' })
    await expect(list.getByText('S01E0', { exact: false }).first()).toBeVisible()
    await expect(page.getByText('only for a terminal')).toHaveCount(0)
    await expect(list.getByText(/The episode numbers differ/)).toBeVisible()
    await expect(page.getByText('Encode Spec')).toHaveCount(0)

    // hovering shows the checks, and leaves the focus alone
    const checks = page.getByRole('button', { name: 'All 5 checks passed for S01E01' })
    await checks.hover()
    const details = page.getByRole('dialog', { name: 'Checks of S01E01' })
    await expect(details.getByText('Encode Spec')).toBeVisible()
    await expect(details).not.toBeFocused()
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/pairs-${colorScheme}.png` })
    const { violations } = await new AxeBuilder({ page }).analyze()
    expect(
      violations.map((v) => `${v.id} ${v.nodes.map((n) => `${n.target} ${n.any[0]?.message}`).join(' ')}`),
    ).toEqual([])
    await page.mouse.move(0, 0)
    await expect(details).toHaveCount(0)

    // and so does the keyboard
    await checks.focus()
    await page.keyboard.press('Enter')
    await expect(details).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(details).toHaveCount(0)

    await page.getByRole('button', { name: 'Show the 1 to look at' }).click()
    await expect(list.getByText('S01E03', { exact: true }).first()).toBeVisible()
    await expect(list.getByText('S01E01', { exact: true })).toHaveCount(0)

    await page.setViewportSize({ width: 420, height: 860 })
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(wide).toBeLessThanOrEqual(0)
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/pairs-narrow-${colorScheme}.png` })
  })
}

test('frames are compared, a source is swapped, and the pairs stay on the page', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  let part: object = { state: 'needs_input', question }
  let sent: object | null = null
  await page.route(/\/drafts\/[^/?]+$/, async (route) => {
    if (route.request().method() === 'PATCH') sent = route.request().postDataJSON()
    const response = await route.fetch({ method: 'GET', postData: undefined })
    const draft = await response.json()
    // newer than what the page has
    draft.seq += sent ? 1 : 0
    Object.assign(draft.parts.input, part)
    draft.parts.input.details.pairs = question.pairs
    await route.fulfill({ response, json: draft })
  })
  const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
  const asked: string[] = []
  await page.route(/\/pairs\/\d+\/(source|encode)/, (route) => {
    asked.push(route.request().url().split('/pairs/')[1])
    return route.request().url().includes('/3/source')
      ? route.fulfill({ status: 409, json: { detail: 'The source is not where it was' } })
      : route.fulfill({ contentType: 'image/png', body: Buffer.from(png, 'base64') })
  })
  await page.reload()

  await expect(page.getByText('/encodes/Show.S01')).toBeVisible()
  await expect(page.getByText('There is not enough room for them.')).toBeVisible()

  // the row's own pair, also in the filtered list
  await page.getByRole('button', { name: 'Show the 1 to look at' }).click()
  await page.getByRole('button', { name: 'Compare frames of S01E03' }).click()
  const frames = page.getByRole('dialog', { name: 'Compare frames of S01E03' })
  await expect(frames.getByRole('img')).toHaveCount(2)
  expect(asked.sort()).toEqual(['2/encode?at=0.3', '2/source?at=0.3'])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/frames.png` })
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  await frames.getByRole('button', { name: '70%' }).click()
  await expect.poll(() => asked).toContain('2/source?at=0.7')
  await frames.getByRole('button', { name: 'Next' }).click()
  await expect(page.getByRole('dialog').getByText('The source is not where it was')).toBeVisible()
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Next' })).toBeDisabled()
  await page.getByRole('dialog').getByRole('button', { name: 'Close' }).click()

  // both episodes change places in one go
  await page.getByRole('button', { name: 'Wrong source? S01E03' }).click()
  const fix = page.getByRole('group', { name: /Another source for Show.S01E03/ })
  await fix.getByLabel("Swap with another episode's source").selectOption({ label: `S01E04: ${pair(4).source}` })
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/fix.png`, fullPage: true })
  part = { state: 'error', problem: 'The checks failed', question: null }
  await fix.getByRole('button', { name: 'Swap' }).click()
  await expect
    .poll(() => sent)
    .toEqual({
      answers: {
        'plugin:some-plugin:source:S01E03': '/sources/S01E04.mkv',
        'plugin:some-plugin:source:S01E04': '/sources/S01E03.mkv',
      },
    })

  // a failure has them in sight, and what is settled keeps them folded
  await page.reload()
  await expect(page.getByText('The checks failed')).toBeVisible()
  await expect(page.getByRole('list', { name: 'Encodes and their sources' })).toBeVisible()
  part = {}
  await page.reload()
  await expect(page.getByRole('group', { name: 'Files and sources' })).toContainText('each beside its source')
  await expect(page.getByRole('list', { name: 'Encodes and their sources' })).toBeHidden()
  await fold(page, 'Files and sources')
  await expect(page.getByRole('list', { name: 'Encodes and their sources' })).toBeVisible()
})
