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
