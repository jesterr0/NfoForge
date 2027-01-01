import { expect, test } from '@playwright/test'
import {
  confirmUpload,
  fold,
  now,
  ready,
  record,
  section,
  sentTo,
  start,
  startAt,
  trackerRow,
  settledAxe,
} from './helpers.ts'

test('a release is started, reviewed, changed and uploaded', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  expect(await sentTo(page, 'Start')).toEqual([])

  const row = await trackerRow(page, 'Aither')
  const nfo = row.getByRole('textbox', { name: 'NFO for Aither' })
  await nfo.fill('Written by hand')
  await nfo.blur()
  await expect(row.getByRole('button', { name: 'Undo my changes' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Upload to 2 trackers' })).toBeEnabled()

  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await confirmUpload(page)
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
  // they are called the same, so what tells them apart is shown and none is ticked beforehand
  const radios = now(page).getByRole('radio')
  await expect(radios).toHaveCount(2)
  for (const radio of await radios.all()) await expect(radio).not.toBeChecked()
  await expect(radios.nth(0)).toHaveAccessibleName(/^Remake.*TMDB 1$/)
  await expect(radios.nth(1)).toHaveAccessibleName(/^Remake.*originally Das Remake · TMDB 2$/)
  await expect(radios.nth(1)).toHaveAccessibleDescription('The same story, told again.')
  await expect(now(page).getByRole('link', { name: 'Its page on TMDB 2' })).toHaveAttribute('href', /\/movie\/2$/)
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/remake.png` })
  await now(page).getByRole('button', { name: 'Answer' }).click()
  await expect(radios.nth(0)).toBeFocused() // the browser asks for one
  await radios.nth(1).check()
  await now(page).getByRole('button', { name: 'Answer' }).click()
  await ready(page)
  // nothing left to say, and the keyboard is still where the question was
  await expect(now(page)).toHaveText('')
  await expect(now(page)).toBeFocused()

  // asks TMDB again, not which title it is
  const redone = page.waitForResponse((r) => r.url().endsWith('/parts/match/redo'))
  await page.getByRole('button', { name: 'Refresh metadata' }).click()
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

test('no to a dupe on the only tracker stops there, until told to go on', async ({ page }) => {
  await start(page, 'Dupe.Two')
  await ready(page)
  await page.getByRole('button', { name: 'Take Aither off this release' }).click()
  await expect(now(page)).toContainText('HUNO may already have this release. Go on to the review anyway?')
  await now(page).getByRole('button', { name: 'No', exact: true }).click()
  await expect(now(page)).toContainText('Stopped: HUNO may already have this release')
  await expect(now(page).getByRole('button', { name: 'Delete this draft' })).toBeVisible()
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => v.id)).toEqual([])
  await now(page).getByRole('button', { name: 'Go on anyway' }).click()
  await expect(page.getByRole('checkbox', { name: 'Upload to HUNO anyway' })).toBeVisible()
  await expect(now(page)).toHaveText('')
  expect(await sentTo(page, 'Dupe.Two')).toEqual([])
})

test('an upload that fails is a draft again and says why', async ({ page }) => {
  await start(page, 'Broken')
  await ready(page)
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await confirmUpload(page)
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
  const trackers = section(page, 'Trackers')
  await trackers.getByRole('checkbox', { name: 'HUNO', exact: true }).uncheck()
  await expect(page.getByRole('button', { name: 'Upload to 1 tracker' })).toBeEnabled()

  await page.goto('/#/releases')
  await page.getByRole('button', { name: /^Upload Listed/ }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Left out: HUNO')
  expect(await sentTo(page, 'Listed')).toEqual([])
  const { violations } = await (await settledAxe(page)).analyze()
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
  const trackers = section(page, 'Trackers')
  await expect(trackers).toContainText('No image host is set up, so it gets no screenshots.')
  await expect(trackers).toContainText('Look at 1 tracker')
  await ready(page)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/hostless.png`, fullPage: true })
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  // the line at the top leads to where it is picked
  const top = page.getByRole('paragraph').filter({ hasText: 'No screenshots go to' })
  await top.getByRole('button', { name: 'Aither' }).click()
  await expect(trackers.getByLabel('Image host')).toBeFocused()
  await trackers.getByLabel('Image host').selectOption('Disabled')
  await expect(trackers).not.toContainText('No image host is set up')
})

test('a film without genres is asked about, and can fill a request', async ({ page }) => {
  await start(page, 'Genreless')
  await ready(page)
  const id = page.url().split('/').at(-1)!
  const changed = await page.request.patch(`/api/profiles/config/drafts/${id}`, { data: { trackers: ['ANT'] } })
  expect(changed.ok()).toBe(true)
  await page.getByRole('checkbox', { name: 'drama' }).check()
  await page.getByRole('button', { name: 'Answer', exact: true }).click()
  await ready(page)

  const row = await trackerRow(page, 'Anthelion')
  const box = row.getByLabel('Request it fills (optional)')
  await box.fill('https://anthelion.me/requests.php?action=view&id=12')
  await box.blur()
  const given = async () =>
    (await (await page.request.get(`/api/profiles/config/drafts/${id}`)).json()).request.tracker_requests
  await expect.poll(given).toEqual({ ANTHELION: 'https://anthelion.me/requests.php?action=view&id=12' })
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/request.png`, fullPage: true })
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])

  await box.fill('nonsense')
  await box.blur()
  await expect(page.getByText(/Not a request on Anthelion/).first()).toBeVisible()
  await box.fill('')
  await box.blur()
  await expect.poll(given).toEqual({})
})

test('approved releases go out together', async ({ page }) => {
  for (const release of ['Approve.One', 'Approve.Two']) {
    await start(page, release)
    await ready(page)
    await page.getByRole('button', { name: 'Approve', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Approve for 2 trackers' }).click()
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
  const card = await trackerRow(page, 'Aither')
  const nfo = card.getByRole('textbox', { name: 'NFO for Aither' })
  await nfo.fill(`${await nfo.inputValue()}Added by hand`)
  await card.getByRole('button', { name: 'Compare' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('status')).toHaveText('1 line only in this one, 1 line only in the other.')
  await expect(dialog.getByRole('region', { name: 'What differs' })).toContainText('Added by hand')
  const { violations } = await (await settledAxe(page)).analyze()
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
  await page.getByRole('button', { name: /^Drafts/ }).click()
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
  await page.getByLabel('Pick every release shown').check()
  await expect(bar).toContainText('2 releases picked')
  await bar.getByRole('button', { name: 'Change…' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Change 2 releases' })).toBeDisabled()
  await dialog.getByLabel('Send all of them to').check()
  await dialog.getByLabel('Aither').check()
  await dialog.getByLabel('Give all of them these release notes').check()
  await dialog.getByRole('textbox', { name: 'Release notes' }).fill('For both')
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/bulk.png` })
  await dialog.getByRole('button', { name: 'Change 2 releases' }).click()
  await expect(bar).toContainText('Changed 2 releases.')

  await page.getByRole('row').filter({ hasText: 'Bulk.One' }).getByRole('link').click()
  await ready(page)
  await expect(page.getByRole('button', { name: 'Upload to 1 tracker' })).toBeVisible()
  const notes = await fold(page, 'Notes')
  await expect(notes.getByLabel('Release notes')).toHaveValue('For both')

  await page.goto('/#/releases')
  await page.getByLabel('Find a release').fill('Bulk')
  await page.getByRole('button', { name: /^Drafts/ }).click()
  await page.getByLabel('Pick every release shown').check()
  await expect(async () => {
    await page.getByLabel('Pick every release shown').check()
    await bar.getByRole('button', { name: 'Approve' }).click()
    await expect(bar).toContainText('Approved 2 releases.', { timeout: 3000 })
  }).toPass({ timeout: 30_000 })
  await page.getByLabel('Pick every release shown').check()
  await bar.getByRole('button', { name: 'Delete…' }).click()
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(bar).toContainText('Deleted 2 releases.')
  await expect(page.getByText('None match.')).toBeVisible()
})

test('finished releases are found, picked and deleted at once, and what is picked but not shown is said', async ({
  page,
}) => {
  const bar = page.getByRole('group', { name: 'Picked releases' })
  const dialog = page.getByRole('dialog')
  const find = page.getByLabel('Find a release')
  const upload = async (release: string) => {
    await start(page, release)
    await ready(page)
    await page.getByRole('button', { name: /^Upload to/ }).click()
    await confirmUpload(page)
    await expect(page.getByText('Uploaded to 2 trackers')).toBeVisible()
  }
  // other tests leave some
  for (const kind of ['drafts', 'jobs']) {
    const at = `/api/profiles/config/${kind}`
    for (const job of await (await page.request.get(at)).json())
      if (/bulk/i.test(job.summary.input_name ?? job.name)) await page.request.delete(`${at}/${job.id}`)
  }
  await upload('Bulk.One')
  await upload('Bulk.Two')
  await start(page, 'Bulk.One')
  await ready(page)

  await page.goto('/#/releases')
  // every word, in any order, trackers too
  await find.fill('aither bulk')
  const boxes = page.getByRole('checkbox', { name: /^Pick Bulk/ })
  await expect(boxes).toHaveCount(3)
  await page.getByLabel('Pick every release shown').check()
  await expect(bar).toContainText('3 releases picked')
  // these are for the draft alone
  await expect(bar.getByRole('button', { name: 'Approve 1 draft' })).toBeVisible()
  await expect(bar.getByRole('button', { name: 'Change 1 draft…' })).toBeVisible()
  await find.fill('bulk.two')
  await expect(bar).toContainText('3 releases picked, 2 not shown')
  await bar.getByRole('button', { name: 'Delete…' }).click()
  await expect(dialog.getByRole('listitem')).toHaveCount(3)
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/delete-dialog.png` })
  await dialog.getByRole('button', { name: 'Keep them' }).click()
  await bar.getByRole('button', { name: 'Pick none' }).click()
  await expect(bar).toHaveCount(0)

  // the finished ones alone, and only those the search finds
  await find.fill('bulk')
  await boxes.nth(1).check()
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/releases.png` })
  await page.emulateMedia({ colorScheme: 'dark' })
  const dark = await (await settledAxe(page)).analyze()
  expect(dark.violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  await page.getByRole('button', { name: 'Delete finished 2' }).click()
  await expect(dialog).toContainText('Delete 2 releases from NfoForge?')
  await expect(dialog).toContainText('forgets which trackers they went to')
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(bar).toContainText('Deleted 2 releases.')
  await expect(boxes).toHaveCount(1)
  await expect(page.getByRole('button', { name: /^Delete finished/ })).toHaveCount(0)

  await page.getByLabel('Pick every release shown').check()
  await bar.getByRole('button', { name: 'Delete…' }).click()
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(bar).toContainText('Deleted 1 release.')
  await page.getByRole('button', { name: 'Show all' }).click()
  await expect(find).toHaveValue('')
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
  const open = async () => {
    await page.getByRole('button', { name: 'More' }).click()
    await page.getByRole('menuitem', { name: 'Check the audio' }).click()
  }
  await open()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('status')).toHaveText('FFmpeg is not set up')
  await dialog.getByRole('button', { name: 'Close' }).last().click()
  await expect(page.getByRole('button', { name: 'More' })).toBeFocused()
  fails = false
  await open()
  await expect(dialog.getByLabel('Track')).toContainText('1. PCM, 2 channels')
  await expect(dialog.getByRole('img', { name: 'Frequencies of 1. PCM, 2 channels' })).toBeVisible()
  await expect(dialog.getByRole('status')).toContainText('A hard edge')
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/audio.png` })
})

test('the graphs of an NFO are shown in the review', async ({ page }) => {
  await start(page, 'Graph')
  await ready(page)
  const review = await trackerRow(page, 'Aither')
  const graph = review.getByRole('img', { name: 'Dolby Vision graph' }).filter({ visible: true })
  await expect(graph).toBeVisible()
  await expect.poll(() => graph.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1)
  await expect(review.getByText('HDR10+ graph left out: no tool').filter({ visible: true })).toBeVisible()
  const { violations } = await (await settledAxe(page)).analyze()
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

test('while the files are read there is no pile of waiting cards, and trackers can be taken off', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  // the real draft, as it is while its files are read
  let reading = true
  const early = (draft: { state: string; progress: object | null; parts: { [part: string]: object } }) => {
    if (!reading) return
    draft.state = 'working'
    draft.progress = { stage: 'input', message: 'Reading MediaInfo', current: 3, total: 6, percent: 50 }
    for (const part of Object.keys(draft.parts))
      draft.parts[part] = { state: part === 'input' ? 'working' : 'stale', problem: '', question: null, details: {} }
  }
  const taken: string[][] = []
  await page.route(/\/drafts\/[^/?]+$/, async (route) => {
    if (route.request().method() === 'PATCH') taken.push(route.request().postDataJSON().trackers)
    const response = await route.fetch()
    const draft = await response.json()
    early(draft)
    await route.fulfill({ response, json: draft })
  })
  // what the server really does would be told over this
  await page.route(/\/drafts\/[^/]+\/stream/, (route) =>
    // all of it afterwards: the server does not know that some of it was made up
    reading
      ? route.abort()
      : route.continue({
          url: route
            .request()
            .url()
            .replace(/after=\d+/, 'after=0'),
        }),
  )
  await page.reload()

  await expect(page.getByRole('progressbar', { name: 'Reading MediaInfo' })).toBeVisible()
  await expect(now(page)).toContainText('Checking the files')
  await expect(now(page)).toContainText('3/6')
  await expect(page.getByText('Waiting for')).toHaveCount(0)
  await expect(section(page, 'Presentation')).toHaveCount(0)
  const match = section(page, 'Release')
  await expect(match.getByText('It is looked up by itself once the files are read.')).toBeVisible()
  const trackers = section(page, 'Trackers')
  await expect(trackers.getByRole('list', { name: 'Goes to' }).getByRole('listitem')).toHaveCount(2)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/early.png`, fullPage: true })
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  await trackers.getByRole('button', { name: 'Take HUNO off this release' }).click()
  await expect(trackers.getByRole('list', { name: 'Goes to' }).getByRole('listitem')).toHaveCount(1)
  expect(taken).toHaveLength(1)

  // the search opened meanwhile goes away once there is a title, and comes back when asked for
  const tmdb_id = (
    await (
      await page.request.get(page.url().replace(/#.*/, `api/profiles/config/drafts/${page.url().split('/').pop()}`))
    ).json()
  ).parts.match.details.tmdb_id
  const results = [{ key: 'one', title: 'The Movie', year: 2024, media_type: 'Movie', tmdb_id, preferred: true }]
  await page.route(/\/search(\?|$)/, (route) => route.fulfill({ json: { query: 'The Movie', results } }))
  await match.getByRole('button', { name: 'Pick the title myself' }).click()
  await expect(match.getByLabel('Title to search for')).toBeVisible()
  await expect(match.getByRole('list', { name: 'TMDB results' })).toBeVisible()
  await page.locator('h2').first().click()
  reading = false
  await trackers.getByRole('button', { name: /^HUNO/ }).click()
  await ready(page)
  await expect(match.getByLabel('Title to search for')).toHaveCount(0)
  await match.getByRole('button', { name: 'Not this one' }).click()
  await match.getByRole('button', { name: /^Keep/ }).click()
  await expect(match.getByLabel('Title to search for')).toHaveCount(0)
})

test('the year and the IDs can be set by hand', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  const match = section(page, 'Release')
  const patched = () =>
    page.waitForRequest((request) => request.method() === 'PATCH').then((request) => request.postDataJSON())

  // without an IMDb ID it warns, and can be uploaded all the same
  await expect(match).toContainText('No IMDb ID was found')
  await expect(match).toContainText('1 to check')
  await expect(match.getByRole('link', { name: 'look for it on IMDb' })).toHaveAttribute('href', /imdb\.com\/find/)
  await expect(page.getByRole('button', { name: /^Upload to/ })).toBeEnabled()

  await match.getByRole('button', { name: /^Year to use/ }).click()
  let sent = patched()
  await match.getByLabel('Year to use', { exact: true }).last().fill('2023')
  await match.getByLabel('Year to use', { exact: true }).last().press('Tab')
  expect(await sent).toEqual({ year: 2023 })
  await ready(page)
  await expect(match.getByText(/\(2023\)/).first()).toBeVisible()

  // an IMDb ID that TMDB has on another title is asked about
  const found = { key: 'one', title: 'By Design', year: 2026, media_type: 'Movie', tmdb_id: '1355496', preferred: true }
  await page.route(/\/search(\?|$)/, (route) => route.fulfill({ json: { query: 'x', results: [found] } }))
  const edit = match.getByRole('button', { name: 'Edit IDs' })
  await match.getByRole('button', { name: 'IMDb Add ID' }).click()
  await expect(match.getByLabel('IMDb ID or link')).toBeVisible()
  await edit.click()
  const use = match.getByRole('button', { name: 'Use these IDs' })
  await edit.click()
  const was = await match.getByLabel('TMDB ID or link').inputValue()
  expect(was).toMatch(/^\d+$/)
  await expect(use).toBeDisabled()
  await match.getByLabel('IMDb ID or link').fill('tt33365660')
  await use.click()
  await expect(match.getByText(/TMDB has tt33365660 on/)).toBeVisible()
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/ids.png`, fullPage: true })
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  sent = patched()
  await match.getByRole('button', { name: /^Keep/ }).click()
  expect(await sent).toMatchObject({ tmdb_id: `https://www.themoviedb.org/movie/${was}`, imdb_id: 'tt33365660' })
  await ready(page)
  await expect(match.getByRole('link', { name: 'IMDb tt33365660' })).toBeVisible()
  await expect(match).not.toContainText('No IMDb ID was found')
  await expect(match).not.toContainText('to check')

  await edit.click()
  await match.getByLabel('IMDb ID or link').fill('tt33365661')
  await use.click()
  sent = patched()
  await match.getByRole('button', { name: 'By Design (2026)' }).click()
  expect(await sent).toMatchObject({ tmdb_id: 'https://www.themoviedb.org/movie/1355496', imdb_id: 'tt33365661' })
  await ready(page)

  // the search has the IDs too, and each result's page
  await page.route(/\/runtimes\?/, (route) => route.fulfill({ json: { '1355496': 91 } }))
  await match.getByRole('button', { name: 'Not this one' }).click()
  await expect(
    match.getByRole('list', { name: 'TMDB results' }).getByRole('link', { name: 'TMDB 1355496' }),
  ).toBeVisible()
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/search.png`, fullPage: true })
  await match.getByLabel('TMDB ID or link').fill('7')
  sent = patched()
  await use.click()
  expect(await sent).toEqual({ tmdb_id: '7', imdb_id: null, tvdb_id: null, mal_id: null })
})

test('a year that differs from the file name is asked about, and holds nothing up', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  // the real draft, of a file that says another year than TMDB
  let year: number | null = null
  await page.route(/\/drafts\/[^/]+\/stream/, (route) => route.abort())
  await page.route(/\/drafts\/[^/?]+$/, async (route) => {
    if (route.request().method() === 'PATCH') year = route.request().postDataJSON().year
    const response = await route.fetch({ method: 'GET', postData: undefined })
    const draft = await response.json()
    draft.seq += year ? 1 : 0
    draft.request.year = year
    Object.assign(draft.parts.match.details, { file_year: 2025, tmdb_year: 2026, year: year ?? 2026 })
    draft.parts.match.details.imdb_id = 'tt33365660'
    draft.parts.input.details.length = { file: 91.2, film: 91.2 }
    await route.fulfill({ response, json: draft })
  })
  await page.reload()
  await ready(page)
  const release = section(page, 'Release')
  await expect(release).toContainText('The file name says 2025 and TMDB says 2026.')
  await expect(release).toContainText('1 to check')
  await expect(page.getByRole('button', { name: /^Upload to/ })).toBeEnabled()
  // the logos are there, not only their places
  const logos = release.getByRole('link', { name: /^(TMDB|IMDb)/ }).locator('img')
  await expect(logos).toHaveCount(2)
  for (const logo of await logos.all())
    await expect.poll(() => logo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/year.png`, fullPage: true })
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])

  // two of a kind are told apart by how long they run
  const results = [
    { key: 'a', title: 'Christmas by Design', year: 2025, media_type: 'Movie', tmdb_id: '1574364', preferred: false },
    { key: 'b', title: 'By Design', year: 2026, media_type: 'Movie', tmdb_id: '1355496', preferred: true },
  ]
  await page.route(/\/search(\?|$)/, (route) => route.fulfill({ json: { query: 'By Design', results } }))
  await page.route(/\/runtimes\?/, (route) => route.fulfill({ json: { '1574364': 85, '1355496': 91 } }))
  await release.getByRole('button', { name: 'Not this one' }).click()
  await expect(release).toContainText('The file runs 91 minutes.')
  const found = release.getByRole('list', { name: 'TMDB results' }).getByRole('listitem')
  await expect(found.nth(0)).toContainText('85 min')
  await expect(found.nth(0)).not.toContainText('as long as the file')
  await expect(found.nth(1)).toContainText('as long as the file')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/runtimes.png`, fullPage: true })

  await release.getByRole('button', { name: 'Use 2025', exact: true }).click()
  await expect(release).not.toContainText('to check')
  expect(year).toBe(2025)
})

test('progress, the question and carrying on are in one place', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  // the real draft, as it is when an input plugin asks something the first time
  const question = {
    id: 'plugin:some-plugin:checks',
    kind: 'plugin',
    prompt: 'The checks passed. Continue with this release?',
    shape: 'confirm',
    hint: '',
    options: [],
    default: true,
    listing: [],
    pairs: [],
  }
  let input: object = { state: 'working', question: null }
  let answered = false
  await page.route(/\/drafts\/[^/]+\/stream/, (route) => route.abort())
  await page.route(/\/drafts\/[^/?]+$/, async (route) => {
    if (route.request().method() === 'PATCH') {
      answered = true
      input = { state: 'working', question: null }
    }
    const response = await route.fetch({ method: 'GET', postData: undefined })
    const draft = await response.json()
    draft.seq += answered ? 1 : 0
    const asks = (input as { state: string }).state === 'needs_input'
    draft.state = asks ? 'needs_input' : 'working'
    draft.ready = false
    draft.progress = asks
      ? null
      : { stage: 'input', message: 'Opening encodes', current: null, total: null, percent: null }
    for (const part of Object.keys(draft.parts))
      draft.parts[part] = { state: 'stale', problem: '', question: null, details: {} }
    Object.assign(draft.parts.input, input)
    await route.fulfill({ response, json: draft })
  })
  await page.reload()
  await expect(now(page)).toContainText('Checking the files')
  const bar = now(page).getByRole('progressbar', { name: 'Opening encodes' })
  await expect(bar).toBeVisible()
  // it moves, since one that stands still looks stuck
  const left = () => bar.locator('div').evaluate((div) => div.getBoundingClientRect().left)
  const before = await left()
  await expect.poll(left).not.toBe(before)

  input = { state: 'needs_input', question }
  await page.reload()
  await expect(now(page)).toContainText('Continue with this release?')
  await expect(now(page).getByRole('progressbar')).toHaveCount(0)
  await expect(page.locator('#upload-plan')).toContainText('1 question needs you')
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/asks.png` })
  // the line at the top leads to it
  await page.getByRole('button', { name: '1 question needs you.' }).click()
  await expect(now(page)).toBeFocused()
  await now(page).getByRole('button', { name: 'Yes' }).click()
  await expect(now(page)).toContainText('Got it. Carrying on with the files')
  await expect(now(page)).toBeFocused()
})

test('a title TMDB does not find is picked where that is said', async ({ page }) => {
  const results = [{ key: 'one', title: 'Found', year: 2024, media_type: 'Movie', tmdb_id: '5', preferred: false }]
  await page.route(/\/search(\?|$)/, (route) => route.fulfill({ json: { query: 'Lost', results } }))
  await start(page, 'Lost')
  await expect(now(page)).toContainText('TMDB has no results')
  await expect(page.locator('#upload-plan')).toContainText('1 thing needs you')
  await expect(now(page).getByRole('button', { name: 'Try again' })).toBeVisible()
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/lost.png` })
  await now(page)
    .getByRole('button', { name: /^Use Found/ })
    .click()
  await ready(page)
  await expect(now(page)).toHaveText('')
  await expect(section(page, 'Release')).toContainText('Set by you.')
})

test('several files are given their season and episodes in one go', async ({ page }) => {
  const { media } = await record(page)
  await startAt(page, `${media}/../series/Season.Show.S01.1080p.WEB-DL-GRP`)
  await expect(now(page)).toContainText('2 files have no episode yet')
  const bulk = now(page).getByRole('form', { name: 'Set all 2 files listed here' })
  await bulk.getByLabel('Season').fill('1')
  // nothing is sent while a file would be left without an episode
  await bulk.getByRole('button', { name: 'Set 2 files' }).click()
  await expect(bulk.getByRole('alert')).toContainText('2 files have no episode')
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  await bulk.getByLabel('First episode').fill('2')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/bulk.png` })
  const sent: unknown[] = []
  page.on('request', (request) => request.method() === 'PATCH' && sent.push(request.postDataJSON()))
  await bulk.getByLabel('First episode').press('Enter')
  await ready(page)
  expect(sent).toEqual([
    {
      episode_map: {
        'Unnumbered.A.Hybrid.mkv': { season: 1, episodes: [2] },
        'Unnumbered.B.Hybrid.mkv': { season: 1, episodes: [3] },
      },
    },
  ])

  const episodes = await fold(page, 'Episodes')
  await expect(episodes.getByText('set by you', { exact: true })).toHaveCount(2)
  await episodes.getByRole('button', { name: 'Back to how they were matched' }).click()
  await expect(now(page)).toContainText('2 files have no episode yet')
})

test('files without an episode are given one, one after the other, and a change moves nothing', async ({ page }) => {
  const { media } = await record(page)
  await startAt(page, `${media}/../series/Season.Show.S01.1080p.WEB-DL-GRP`)
  await expect(now(page)).toContainText('2 files have no episode yet')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/episodes.png` })
  const numbers = (file: string) => now(page).getByRole('textbox', { name: `Episodes Unnumbered.${file}.Hybrid.mkv` })
  await numbers('A').fill('2')
  await numbers('A').press('Tab')
  // the second can be typed while the first is taken in
  await numbers('B').fill('3')
  await expect(now(page)).toContainText('One file has no episode yet')
  await expect(numbers('B')).toHaveValue('3')
  await numbers('B').press('Enter')
  await ready(page)
  await expect(now(page)).toHaveText('')

  const episodes = await fold(page, 'Episodes')
  await expect(episodes.getByRole('row')).toHaveCount(4)
  await expect(episodes).toContainText('set by you')

  // no title is alike enough for these two either way
  const alike = episodes.getByLabel('Match by episode title')
  await expect(alike).toHaveValue('75')
  await alike.selectOption('0')
  await ready(page)
  await expect(alike).toHaveValue('0')

  // what every file name has is taken off all of them at once
  const names = section(page, 'Presentation').getByRole('list', { name: /^Names/ })
  await expect(names.getByRole('listitem')).toHaveCount(4)
  await expect(names.getByText(/HYBRID$|HYBRID\.mkv$/)).toHaveCount(4)
  const change = await fold(page, 'Change the names')
  await change.getByRole('checkbox', { name: 'HYBRID' }).uncheck()
  await expect(names.getByText(/HYBRID/)).toHaveCount(0)
  await ready(page)
  await expect(change).toContainText('set by you')
  const each = await fold(page, 'Each episode')
  await expect(each.getByRole('list', { name: 'Each episode' })).not.toContainText('HYBRID')
  if (process.env.SHOTS) {
    const tall = await page.locator('main').evaluate((main) => main.scrollHeight)
    await page.setViewportSize({ width: 1280, height: tall + 40 })
    await page.emulateMedia({ colorScheme: 'dark' })
    await page.screenshot({ path: `${process.env.SHOTS}/season.png` })
    await page.setViewportSize({ width: 1280, height: 900 })
  }

  // a change is worked out without the box at the top coming back, so what is worked on stays where it is
  const hybrid = change.getByRole('checkbox', { name: 'HYBRID' })
  await hybrid.scrollIntoViewIfNeeded()
  const top = () => hybrid.evaluate((box) => box.getBoundingClientRect().top)
  const before = await top()
  const seen = await page.evaluateHandle(() => {
    const found: string[] = []
    const box = document.getElementById('now')!
    new MutationObserver(() => found.push(box.textContent!.trim())).observe(box, { childList: true, subtree: true })
    return found
  })
  await hybrid.check()
  await expect(names.getByText(/HYBRID/)).toHaveCount(4)
  await ready(page)
  expect((await seen.jsonValue()).filter(Boolean)).toEqual([])
  expect(await top()).toBe(before)

  // a token's value, and the template, for this release alone
  const own = await fold(page, 'Tokens for this release')
  await own.getByRole('button', { name: 'Add' }).click()
  await own.getByRole('combobox', { name: 'Name' }).fill('nonsense')
  await expect(own).toContainText('Not a token')
  await own.getByRole('combobox', { name: 'Name' }).fill('title_clean')
  await own.getByRole('textbox', { name: 'Value' }).fill('Quite Another')
  await own.getByRole('button', { name: 'Use these' }).click()
  await expect(names.getByText(/Quite.Another/)).toHaveCount(4)
  await own.getByLabel('File name template').fill('Mine E{episode_number}')
  await own.getByLabel('File name template').press('Enter')
  await expect(names.getByText(/Mine.E/)).toHaveCount(3)
  await ready(page)
  await expect(own).toContainText('set by you')
  await own.getByRole('button', { name: "Back to the profile's" }).click()
  await expect(names.getByText(/Quite.Another|Mine.E/)).toHaveCount(0)
  await expect(own.getByRole('textbox', { name: 'Value' })).toHaveCount(0)
})

test('it says whose NFO is read, and the trackers to add line up', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  const row = await trackerRow(page, 'Aither')
  const tick = row.getByRole('checkbox', { name: 'Aither', exact: true })
  const nfo = row.getByRole('textbox', { name: 'NFO for Aither' })
  await page.setViewportSize({ width: 1280, height: 500 })
  await nfo.evaluate((box) => box.scrollIntoView({ block: 'end' }))
  await expect(tick).toBeInViewport({ ratio: 1 })
  // and it is not under the pinned bar
  await tick.click({ trial: true })
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/tracker-stuck.png` })

  await page.setViewportSize({ width: 1280, height: 900 })
  const add = section(page, 'Trackers').getByRole('group', { name: 'Add a tracker' })
  await add.getByRole('button', { name: /^Show \d+ trackers not set up/ }).click()
  const boxes = await add
    .getByRole('button', { name: /not set up$/ })
    .filter({ hasNotText: 'Hide' })
    .evaluateAll((all) => all.map((one) => one.getBoundingClientRect().width))
  expect(boxes.length).toBeGreaterThan(4)
  expect(Math.max(...boxes) - Math.min(...boxes)).toBeLessThan(1)
  await add.scrollIntoViewIfNeeded()
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/tracker-add.png` })
})

test('two trackers are open at once, each with its own NFO', async ({ page }) => {
  await start(page, 'Start')
  await ready(page)
  const one = await trackerRow(page, 'Aither')
  const two = await trackerRow(page, 'HUNO')
  await one.getByRole('textbox', { name: 'NFO for Aither' }).fill('For the first')
  await two.getByRole('textbox', { name: 'NFO for HUNO' }).fill('For the second')
  await two.getByRole('textbox', { name: 'NFO for HUNO' }).blur()
  await expect(one).toContainText('NFO edited')
  await expect(two).toContainText('NFO edited')
  await page.reload()
  await ready(page)
  // none is open by itself, so each one's name is in sight
  for (const row of [one, two])
    await expect(row.getByRole('button', { name: /^NFO and options/ })).toHaveAttribute('aria-expanded', 'false')
  await trackerRow(page, 'Aither')
  await trackerRow(page, 'HUNO')
  await expect(two.getByRole('textbox', { name: 'NFO for HUNO' })).toHaveValue('For the second')
  await expect(one.getByRole('textbox', { name: 'NFO for Aither' })).toHaveValue('For the first')
  for (const [name, scheme, width] of [
    ['light', 'light', 1280],
    ['dark', 'dark', 1280],
    ['phone', 'dark', 420],
  ] as const) {
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ colorScheme: scheme })
    const { violations } = await (await settledAxe(page)).analyze()
    expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(wide).toBeLessThanOrEqual(0)
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/page-${name}.png`, fullPage: true })
  }
})

test("an encode's log is taken from a file on the server", async ({ page }) => {
  const { media } = await record(page)
  const film = media.replace(/media$/, 'more') + '/Old.Encode.2024.1080p.BluRay.x264-GRP.mkv'
  await startAt(page, film)
  await ready(page)
  const notes = await fold(page, 'Notes')
  const file = notes.getByRole('textbox', { name: 'Take it from a log' })
  await file.fill(film)
  await notes.getByRole('button', { name: 'Use this log' }).click()
  await expect(notes.getByRole('alert')).toContainText('No VideoForge record was found')
  await file.fill(film.replace(/\.2024.*/, '_staxrip.log'))
  await notes.getByRole('button', { name: 'Use this log' }).click()
  await expect(notes.getByRole('textbox', { name: 'Encode logs' })).toHaveValue(
    'x264 [info]: frame I:20 Avg QP:17.39\nencoded 120 frames, 48.00 fps',
  )
  await expect(file).toHaveValue('')
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await notes.screenshot({ path: `${process.env.SHOTS}/encode-log.png` })
  await ready(page)
})
