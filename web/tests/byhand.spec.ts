import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { confirmUpload, ready, record, section, sentTo, startAt, settledAxe } from './helpers.ts'

async function accessible(page: Page) {
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
}

const shot = async (page: Page, name: string) => {
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage: true })
}

async function byHand(page: Page) {
  const { media } = await record(page)
  await startAt(page, `${media.replace(/media$/, 'more')}/By.Hand.2024.1080p.BluRay.x264-GRP.mkv`)
}

/** Turns "Upload to this tracker" on or off for some trackers. */
async function uploads(page: Page, on: boolean) {
  const at = '/api/profiles/config/settings'
  const { version } = await (await page.request.get(at)).json()
  const changes = { 'tracker.aither.upload_enabled': on, 'tracker.huno.upload_enabled': on }
  const saved = await page.request.put(at, { data: { version, changes } })
  expect(saved.ok(), await saved.text()).toBe(true)
}

test('with uploads off the files are made, to download and upload by hand', async ({ page }) => {
  await uploads(page, false)
  try {
    await byHand(page)
    await expect(page.locator('#upload-plan')).toContainText('without uploading', { timeout: 30_000 })
    await page.getByRole('button', { name: 'Make files for 2 trackers' }).click()
    await confirmUpload(page)
    await expect(page.getByText('Files made for 2 trackers, nothing uploaded')).toBeVisible()
    const files = page.getByRole('region', { name: 'Files', exact: true })
    await expect(files.getByRole('link', { name: /^Torrent for/ })).toHaveCount(2)
    const waits = page.waitForEvent('download')
    await files.getByRole('link', { name: 'Torrent for Aither' }).click()
    const torrent = await waits
    expect(torrent.suggestedFilename()).toMatch(/^By\.Hand.*\.torrent$/)
    expect(readFileSync(await torrent.path()).toString()).toContain('4:info')
    await files.getByText('Show the NFO').first().click()
    await expect(files.getByRole('region', { name: 'NFO of Aither' })).toContainText('By.Hand')
    await accessible(page)
    await shot(page, 'by-hand-made')
    expect(await sentTo(page, 'By.Hand')).toEqual([])

    // still there when it is opened again
    await page.reload()
    await expect(files.getByRole('link', { name: 'Download all' })).toBeVisible()
    // its buttons are evenly spaced
    const row = files.getByRole('listitem').first()
    const boxes = [
      await row.getByRole('link', { name: 'NFO for Aither' }).boundingBox(),
      await row.getByRole('button', { name: 'Copy NFO of Aither' }).boundingBox(),
      await row.getByRole('button', { name: 'Copy title of Aither' }).boundingBox(),
    ].map((box) => box!)
    const gaps = [1, 2].map((n) => boxes[n].x - boxes[n - 1].x - boxes[n - 1].width)
    expect(gaps[1]).toBeCloseTo(gaps[0], 0)
    await accessible(page)
    await shot(page, 'by-hand-saved')

    // once it was uploaded by hand it counts as uploaded, until that is taken back
    const state = page.locator('dl')
    await files.getByRole('button', { name: 'I uploaded it to Aither' }).click()
    await expect(state).toContainText('Uploaded to Aither')
    await expect(files).toContainText('uploaded by hand')
    await expect(files.getByRole('listitem').first()).toContainText('Aither') // it stays where it was
    await accessible(page)
    await shot(page, 'by-hand-uploaded')
    await files.getByRole('button', { name: 'Undo: it is not on Aither' }).click()
    await expect(state).toContainText('Not uploaded to Aither, HUNO')
  } finally {
    await uploads(page, true)
  }
})

test('one release only has its files made for one tracker, and is uploaded to the other', async ({ page }) => {
  await byHand(page)
  await ready(page)
  const upload = page.getByRole('button', { name: /^Upload to/ }).first()
  await expect(upload).toHaveText('Upload to 2 trackers')
  const only = section(page, 'Trackers').getByRole('checkbox', { name: 'Only make the files for HUNO' })
  await only.check()
  await expect(upload).toHaveText('Upload to 1 tracker')
  await expect(page.locator('#upload-plan')).toContainText('makes the torrent and NFO for HUNO without uploading')
  await page.reload()
  await expect(only).toBeChecked()
  await accessible(page)
  await only.scrollIntoViewIfNeeded()
  await shot(page, 'only-files')
  await upload.click()
  await confirmUpload(page)
  await expect(page.getByText('Uploaded to 1 tracker')).toBeVisible()
  await expect(page.getByText('Torrent and NFO made, not uploaded')).toHaveCount(1)
  expect((await sentTo(page, 'By.Hand')).at(-1)).toEqual(['Aither'])
})

test('a tracker that takes no series is left out of one, and stays ticked', async ({ page }) => {
  const { media } = await record(page)
  await page.goto('/#/upload')
  await page.getByRole('button', { name: /not set up$/ }).click()
  const picks = page.getByRole('group', { name: 'Trackers' })
  await picks.getByRole('checkbox', { name: 'Anthelion' }).check()
  await shot(page, 'left-out-upload')
  await page
    .getByLabel('Release', { exact: true })
    .fill(media.replace(/media$/, 'series') + '/Season.Show.S01.1080p.WEB-DL-GRP')
  await page.getByRole('button', { name: 'Start', exact: true }).click()
  await expect(page).toHaveURL(/#\/releases\/.+/)
  const id = page.url().split('/').at(-1)!
  const files = Object.fromEntries(
    ['A', 'B'].map((x, n) => [`Unnumbered.${x}.Hybrid.mkv`, { season: 1, episodes: [n + 2] }]),
  )
  const changed = await page.request.patch(`/api/profiles/config/drafts/${id}`, { data: { episode_map: files } })
  expect(changed.ok(), await changed.text()).toBe(true)
  const trackers = section(page, 'Trackers')
  await expect(trackers).toContainText('Anthelion does not take series.', { timeout: 30_000 })
  await accessible(page)
  await shot(page, 'left-out')

  await page.goto('/#/upload')
  await expect(picks.getByRole('checkbox', { name: 'Anthelion' })).toBeChecked()
  // as the other tests expect it
  await page.request.delete(`/api/profiles/config/drafts/${id}`)
  await uploadsTicked(page)
})

async function uploadsTicked(page: Page) {
  const at = '/api/profiles/config/settings'
  const { version } = await (await page.request.get(at)).json()
  const saved = await page.request.put(at, { data: { version, changes: { 'tracker.anthelion.enabled': false } } })
  expect(saved.ok(), await saved.text()).toBe(true)
}
