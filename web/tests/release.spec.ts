import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { part, ready, record, sentTo, start } from './helpers.ts'

test('a release is started, reviewed, changed and uploaded', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  expect(await sentTo(page, 'Start')).toEqual([])

  const review = await part(page, 'Review')
  await review.getByRole('tab', { name: /Aither/ }).click()
  const nfo = review.getByRole('tabpanel').filter({ visible: true }).getByLabel('NFO', { exact: true })
  await nfo.fill('Written by hand')
  await nfo.blur()
  await expect(review.getByRole('button', { name: 'Undo my changes' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Upload to 2 trackers' })).toBeEnabled()

  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await expect(page.getByText('Uploaded to 2 trackers')).toBeVisible()
  const sent = (await record(page)).uploads.filter((u) => u.release.startsWith('Start'))
  expect(sent).toHaveLength(1)
  expect(sent[0].trackers.sort()).toEqual(['Aither', 'HUNO'])
  expect(sent[0].nfos.AITHER).toBe('Written by hand')
})

test('a release with two matches asks which it is', async ({ page }) => {
  await start(page, 'Remake')
  await expect(page.locator('#upload-plan')).toContainText('needs you')
  await expect(page.getByRole('button', { name: 'Upload', exact: true })).toBeDisabled()
  const match = await part(page, 'Match')
  await match.getByRole('radio').nth(1).check()
  await match.getByRole('button', { name: 'Answer' }).click()
  await ready(page)

  // asks TMDB again, not which title it is
  const redone = page.waitForResponse((r) => r.url().endsWith('/parts/match/redo'))
  await match.getByRole('button', { name: 'Refresh metadata' }).click()
  expect((await redone).ok()).toBe(true)
  await ready(page)
})

test('a tracker with a dupe is left out until it is ticked, also after a reload', async ({ page }) => {
  await start(page, 'Dupe.One')
  await ready(page)
  await expect(page.getByRole('button', { name: 'Upload to 1 tracker' })).toBeEnabled()

  const anyway = page.getByRole('checkbox', { name: 'Upload to HUNO anyway' })
  await expect(anyway).not.toBeChecked()
  await anyway.check()
  await expect(page.getByRole('button', { name: 'Upload to 2 trackers' })).toBeEnabled()

  await page.reload()
  await ready(page)
  await expect(anyway).toBeChecked()
  await expect(page.getByRole('button', { name: 'Upload to 2 trackers' })).toBeEnabled()
  expect(await sentTo(page, 'Dupe.One')).toEqual([])
})

test('an upload that fails is a draft again and says why', async ({ page }) => {
  await start(page, 'Broken')
  await ready(page)
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await expect(page.getByText('The pretend tracker is down').first()).toBeVisible()
  await page.reload()
  await expect(page.getByText('The upload stopped before anything reached a tracker.')).toBeVisible()
  expect(await sentTo(page, 'Broken')).toEqual([])
})

test('an upload cut off by a restart is opened again for the trackers without it', async ({ page }) => {
  await start(page, 'Cut.Off')
  await ready(page)
  const id = decodeURIComponent(page.url().split('/').at(-1)!)
  expect((await page.request.post(`/api/tests/cut-off/${encodeURIComponent(id)}`)).ok()).toBe(true)
  await page.reload()
  await page.getByRole('group', { name: 'Tick the ones that have it' }).getByLabel('Aither').check()
  await page.getByRole('button', { name: 'Open it again' }).click()
  await ready(page)
  await expect(page.getByRole('button', { name: 'Upload to 1 tracker' })).toBeEnabled()
  expect(await sentTo(page, 'Cut.Off')).toEqual([])
})

test('a release is uploaded from the list once that is confirmed', async ({ page }) => {
  await start(page, 'Listed')
  await ready(page)
  await expect(page.getByText('Listed.2024.1080p.BluRay.x264-GRP', { exact: false }).first()).toBeVisible()
  // left out on its page, so also here
  const trackers = await part(page, 'Trackers')
  await trackers.getByRole('checkbox', { name: 'HUNO' }).uncheck()
  await expect(page.getByRole('button', { name: 'Upload to 1 tracker' })).toBeEnabled()

  await page.goto('/#/releases')
  await page.getByRole('button', { name: /^Upload Listed/ }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Left out: HUNO')
  expect(await sentTo(page, 'Listed')).toEqual([])
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/go.png` })
  await dialog.getByRole('button', { name: 'Upload to 1 tracker' }).click()
  await expect(page.getByText('Uploaded to 1 tracker')).toBeVisible()
  expect(await sentTo(page, 'Listed')).toEqual([['Aither']])
})

test('a tracker without an image host says so', async ({ page }) => {
  await start(page, 'Hostless')
  await ready(page)
  const { media } = await record(page)
  const id = page.url().split('/').at(-1)!
  const changed = await page.request.patch(`/api/profiles/config/drafts/${id}`, {
    data: { screenshot_dir: `${media}/shots`, trackers: ['ATH'] },
  })
  expect(changed.ok()).toBe(true)
  const trackers = await part(page, 'Trackers')
  await expect(trackers).toContainText('No image host is set up, so it gets no screenshots.')
  await expect(trackers).toContainText('Look at 1 tracker')
  await ready(page)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/hostless.png`, fullPage: true })
  await trackers.getByLabel('Image host').selectOption('Disabled')
  await expect(trackers).not.toContainText('No image host is set up')
})

test('approved releases go out together', async ({ page }) => {
  for (const release of ['Approve.One', 'Approve.Two']) {
    await start(page, release)
    await ready(page)
    await page.getByRole('button', { name: 'Approve', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Take back' })).toBeVisible()
  }
  expect(await sentTo(page, 'Approve')).toEqual([])
  await page.goto('/#/releases')
  await expect(page.getByText('2 approved releases ready to go.')).toBeVisible()
  await page.getByRole('button', { name: 'Upload approved' }).click()
  await expect.poll(async () => (await sentTo(page, 'Approve')).length, { timeout: 20_000 }).toBe(2)
  const order = (await record(page)).uploads.map((u) => u.release).filter((name) => name.startsWith('Approve'))
  expect(order[0]).toContain('One')
})

test('an NFO is compared with the one that was made, and with another tracker', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  const card = await part(page, 'Review')
  const nfo = card.getByRole('textbox', { name: 'NFO' })
  await nfo.fill(`${await nfo.inputValue()}Added by hand`)
  await card.getByRole('button', { name: 'Compare' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('status')).toHaveText('1 line only in this one, 1 line only in the other.')
  await expect(dialog.getByRole('region', { name: 'What differs' })).toContainText('Added by hand')
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/compare.png` })
  await dialog.getByLabel('With').selectOption({ index: 1 })
  await expect(dialog.getByRole('status')).toContainText('only in this one')
  await page.keyboard.press('Escape')
  await card.getByRole('button', { name: 'Undo my changes' }).click()
  await card.getByRole('button', { name: 'Compare' }).click()
  await expect(dialog.getByRole('status')).toHaveText('They are the same.')
})

test('several drafts are changed, approved and deleted at once', async ({ page }) => {
  for (const release of ['Bulk.One', 'Bulk.Two']) {
    await start(page, release)
    await ready(page)
  }
  await page.goto('/#/releases')
  await page.getByLabel('Find a release').fill('Bulk')
  const bar = page.getByRole('group', { name: 'Picked releases' })
  const boxes = page.getByRole('checkbox', { name: /^Pick Bulk/ })
  await boxes.nth(0).hover()
  await page.mouse.down()
  await boxes.nth(1).hover()
  await expect(bar).toContainText('2 releases picked')
  await boxes.nth(0).hover()
  await expect(boxes.nth(1)).not.toBeChecked()
  await page.mouse.up()
  await boxes.nth(1).click({ modifiers: ['Shift'] })
  await expect(boxes.nth(1)).toBeChecked()
  await boxes.nth(1).press('Space')
  await expect(boxes.nth(1)).not.toBeChecked()
  await page.getByLabel('Pick every draft shown').check()
  await expect(bar).toContainText('2 releases picked')
  await bar.getByRole('button', { name: 'Change…' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Change 2 releases' })).toBeDisabled()
  await dialog.getByLabel('Send all of them to').check()
  await dialog.getByLabel('Aither').check()
  await dialog.getByLabel('Give all of them these release notes').check()
  await dialog.getByRole('textbox', { name: 'Release notes' }).fill('For both')
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/bulk.png` })
  await dialog.getByRole('button', { name: 'Change 2 releases' }).click()
  await expect(bar).toContainText('Changed 2 releases.')

  await page.getByRole('row').filter({ hasText: 'Bulk.One' }).getByRole('link').click()
  await ready(page)
  await expect(page.getByRole('button', { name: 'Upload to 1 tracker' })).toBeVisible()
  const notes = await part(page, 'Notes')
  await expect(notes.getByLabel('Release notes')).toHaveValue('For both')

  await page.goto('/#/releases')
  await page.getByLabel('Find a release').fill('Bulk')
  await page.getByLabel('Pick every draft shown').check()
  await expect(async () => {
    await page.getByLabel('Pick every draft shown').check()
    await bar.getByRole('button', { name: 'Approve' }).click()
    await expect(bar).toContainText('Approved 2 releases.', { timeout: 3000 })
  }).toPass({ timeout: 30_000 })
  await page.getByLabel('Pick every draft shown').check()
  await bar.getByRole('button', { name: 'Delete…' }).click()
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(bar).toContainText('Deleted 2 releases.')
  await expect(page.getByText('None match.')).toBeVisible()
})

test('the frequencies of an audio track are shown', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
  let fails = true
  await page.route('**/audio/0', (route) =>
    fails
      ? route.fulfill({ status: 409, json: { detail: 'FFmpeg is not set up' } })
      : route.fulfill({ contentType: 'image/png', body: Buffer.from(png, 'base64') }),
  )
  const open = page.getByRole('button', { name: 'Check the audio' })
  await open.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('status')).toHaveText('FFmpeg is not set up')
  await dialog.getByRole('button', { name: 'Close' }).last().click()
  fails = false
  await open.click()
  await expect(dialog.getByLabel('Track')).toContainText('1. PCM, 2 channels')
  await expect(dialog.getByRole('img', { name: 'Frequencies of 1. PCM, 2 channels' })).toBeVisible()
  await expect(dialog.getByRole('status')).toContainText('A hard edge')
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/audio.png` })
})

test('the graphs of an NFO are shown in the review', async ({ page }) => {
  await start(page, 'Graph')
  await ready(page)
  const review = await part(page, 'Review')
  const graph = review.getByRole('img', { name: 'Dolby Vision graph' }).filter({ visible: true })
  await expect(graph).toBeVisible()
  await expect.poll(() => graph.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1)
  await expect(review.getByText('HDR10+ graph left out: no tool').filter({ visible: true })).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) {
    for (const [name, scheme, width] of [
      ['light', 'light', 1280],
      ['dark', 'dark', 1280],
      ['phone', 'light', 420],
    ] as const) {
      await page.setViewportSize({ width, height: 900 })
      await page.emulateMedia({ colorScheme: scheme })
      await graph.scrollIntoViewIfNeeded()
      await page.screenshot({ path: `${process.env.SHOTS}/graphs-${name}.png` })
    }
  }
})
