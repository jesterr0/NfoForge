import { expect, test, type Page } from '@playwright/test'
import { confirmUpload, now, ready, record, section, sentTo, start, startAt, settledAxe } from './helpers.ts'

// From one release to the next: what the pinned bar leads to, the keyboard, and an upload that is stopped.

const LONG =
  'Start.With.a.Very.Long.Name.2024.Directors.Cut.Hybrid.2160p.UHD.BluRay.REMUX.DV.HDR10P.HEVC.TrueHD.7.1.Atmos-GRP'
const more = async (page: Page, name: string) => `${(await record(page)).media}/../more/${name}`
const axe = async (page: Page) => {
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
}
const shot = async (page: Page, name: string, fullPage = false) => {
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage })
}
// what a failed test left going would hold up every test after it
test.afterEach(async ({ page }, { status, expectedStatus }) => {
  if (status === expectedStatus) return
  const { current } = await (await page.request.get('/api/runs')).json()
  if (current) await page.request.post(`/api/runs/${current}/cancel`)
})

const sections = (page: Page) => page.getByRole('navigation', { name: 'Sections of this release' })

/** Whether what has the focus is in sight, and not under the pinned bar or the one at the bottom of a phone. */
const seen = (page: Page) =>
  page.evaluate(() => {
    const on = document.activeElement as HTMLElement
    const box = on.getBoundingClientRect()
    if (!on.closest('main') || !box.height) return ''
    const pinned = [...document.querySelectorAll<HTMLElement>('main *')].filter(
      (item) => getComputedStyle(item).position === 'sticky' && item.offsetHeight > 40 && !item.contains(on),
    )
    const covered = pinned.some((item) => {
      const bar = item.getBoundingClientRect()
      return item.getAttribute('class')?.includes('z-20') && box.top < bar.bottom && box.bottom > bar.top
    })
    return covered ? `${on.tagName} ${on.textContent?.trim().slice(0, 40)} at ${Math.round(box.top)}` : ''
  })

test('nothing the keyboard reaches is under the pinned bar', async ({ page }) => {
  await startAt(page, await more(page, `${LONG}.mkv`))
  await ready(page)
  await shot(page, 'long')
  for (const [width, height] of [
    [1280, 700],
    [700, 700],
    [420, 860],
  ]) {
    await page.setViewportSize({ width, height })
    for (const key of ['Tab', 'Shift+Tab']) {
      if (key === 'Tab') await page.locator('main').focus()
      const hidden: string[] = []
      for (let i = 0; i < 45; i++) {
        await page.keyboard.press(key)
        const what = await seen(page)
        if (what) hidden.push(what)
      }
      expect(hidden, `${key} at ${width}`).toEqual([])
    }
  }
})

test('in dark, the pinned bar is lighter than the panels that go under it', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await startAt(page, await more(page, 'Season.Gap.S01.1080p.WEB-DL-GRP'))
  await ready(page)
  await sections(page).getByRole('button', { name: 'Trackers' }).click()
  for (const palette of ['', 'gold', 'indigo', 'ocean', 'forest', 'ember', 'rose', 'slate', 'black']) {
    await page.evaluate((name) => {
      document.documentElement.dataset.palette = name
      document.documentElement.toggleAttribute('data-black', name === 'black')
    }, palette)
    // how light each is, from 0 to 1
    const [bar, panel] = await page.evaluate(() => {
      const light = (item: Element) => {
        const canvas = document.createElement('canvas').getContext('2d')!
        canvas.fillStyle = getComputedStyle(item).backgroundColor
        canvas.fillRect(0, 0, 1, 1)
        const [r, g, b] = canvas.getImageData(0, 0, 1, 1).data
        return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
      }
      const bar = document.querySelector('#upload-plan')!.parentElement!
      return [light(bar), light(document.querySelector('main section')!)]
    })
    expect(bar - panel, palette || 'forge').toBeGreaterThan(0.04)
    await axe(page)
    await shot(page, `dark-${palette || 'forge'}`)
  }
})

test('the bar leads to each section, and says what there is to check', async ({ page }) => {
  await startAt(page, await more(page, 'Season.Gap.S01.1080p.WEB-DL-GRP'))
  await ready(page)
  const release = sections(page).getByRole('button', { name: /^Release/ })
  await expect(release).toHaveText(/\d+ to check/)
  const count = (await release.innerText()).match(/\d+/)![0]
  await expect(section(page, 'Release')).toContainText(`${count} to check`)
  // it can still go out as it is
  await expect(page.getByRole('button', { name: 'Upload to 2 trackers' })).toBeEnabled()
  await axe(page)
  await shot(page, 'check', true)

  const line = section(page, 'Release').getByRole('button', { name: /^Episodes/ })
  if ((await line.getAttribute('aria-expanded')) === 'true') await line.click()
  await release.click()
  await expect(line).toBeFocused()
  await expect(line).toHaveAttribute('aria-expanded', 'true')
  await sections(page).getByRole('button', { name: 'Trackers' }).click()
  await expect(section(page, 'Trackers').getByRole('heading', { level: 3 })).toBeFocused()
  expect(await seen(page)).toBe('')

  // a list that does not fit says so, and can be shown whole
  const names = section(page, 'Presentation').getByRole('list', { name: /^Names/ })
  const height = () => names.evaluate((list) => [list.clientHeight, list.scrollHeight])
  const [shown, whole] = await height()
  expect(whole).toBeGreaterThan(shown)
  await page.getByRole('button', { name: /^Show all \d+ names$/ }).click()
  await expect.poll(async () => (await height())[0]).toBeGreaterThanOrEqual(whole)
  await page.getByRole('button', { name: 'Show fewer names' }).click()
  await expect.poll(async () => (await height())[0]).toBe(shown)
})

test('on a phone the upload is within reach and the bar stays small', async ({ page }) => {
  await page.setViewportSize({ width: 420, height: 860 })
  await startAt(page, await more(page, `${LONG}.mkv`))
  await ready(page)
  await expect(page.getByRole('button', { name: /^Upload to/ })).toHaveCount(1)
  await expect(page.getByRole('button', { name: /^Upload to/ })).toBeInViewport({ ratio: 1 })
  await shot(page, 'phone')
  await section(page, 'Trackers').getByRole('heading', { level: 3 }).scrollIntoViewIfNeeded()
  await expect(page.getByRole('button', { name: /^Upload to/ })).toBeInViewport({ ratio: 1 })
  await axe(page)
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(wide).toBeLessThanOrEqual(0)
})

test('the keyboard approves, goes to the next release and uploads', async ({ page }) => {
  await start(page, 'Bulk.One')
  await ready(page)
  const one = page.url()
  await start(page, 'Bulk.Two')
  await ready(page)
  const two = page.url()

  await page.locator('h2').first().click()
  await page.keyboard.press('a')
  await page.getByRole('dialog').getByRole('button', { name: 'Approve for 2 trackers' }).click()
  await expect(page.getByRole('button', { name: 'Take back' })).toBeVisible()
  await shot(page, 'approved')
  await page.keyboard.press('a')
  await expect(page.getByRole('button', { name: 'Approve', exact: true })).toBeEnabled()
  // a letter typed in a field is only that
  await page.getByRole('button', { name: /^Notes/ }).click()
  await page.getByLabel('Release notes').fill('')
  await page.getByLabel('Release notes').press('a')
  await expect(page.getByLabel('Release notes')).toHaveValue('a')
  await page.getByLabel('Release notes').fill('')
  await page.locator('h2').first().click()
  await ready(page)

  await page.keyboard.press('n')
  await expect(page).not.toHaveURL(two)
  await page.goto(one)
  await ready(page)
  await page.locator('h2').first().click()
  await page.keyboard.press('Control+Enter')
  await confirmUpload(page)
  await expect(page.getByText('Uploaded to 2 trackers')).toBeVisible()
  // what went out, and the way on
  await expect(page.getByRole('region', { name: 'Upload' }).getByRole('listitem').first()).toContainText('Bulk')
  await axe(page)
  await shot(page, 'uploaded')
  await page
    .getByRole('link', { name: /^Next release/ })
    .first()
    .click()
  await expect(page).not.toHaveURL(one)
  await page.request.delete(two.replace(/#.*/, `api/profiles/config/drafts/${two.split('/').pop()}`))
})

test('what stopped an upload and still stands in its way is said once', async ({ page }) => {
  await start(page, 'Broken')
  await ready(page)
  const said = 'This file has no video track'
  await page.route(/\/drafts\/[^/]+\/stream/, (route) => route.abort())
  await page.route(/\/drafts\/[^/?]+$/, async (route) => {
    const response = await route.fetch()
    const draft = await response.json()
    Object.assign(draft, { state: 'error', ready: false, error: said, run: 'gone' })
    Object.assign(draft.parts.names, { state: 'error', problem: said })
    await route.fulfill({ response, json: draft })
  })
  await page.reload()
  await expect(page.getByText(said)).toHaveCount(1)
  await expect(now(page)).toContainText('The upload stopped before anything reached a tracker.')
  await expect(now(page).getByRole('link', { name: 'See its log' })).toBeVisible()
  await expect(now(page).getByRole('button', { name: 'Try again' })).toBeVisible()
  await axe(page)
  await shot(page, 'once')
})

test('the log of an upload stays open, and follows its end until it is scrolled', async ({ page }) => {
  await startAt(page, await more(page, 'Slow.2024.1080p.BluRay.x264-GRP.mkv'))
  await ready(page)
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await confirmUpload(page)
  const log = page.getByRole('list', { name: 'Log' })
  const fromEnd = () => log.evaluate((list) => list.scrollHeight - list.scrollTop - list.clientHeight)
  await expect(log.getByText('Still at it').first()).toBeInViewport()
  expect(await fromEnd()).toBeLessThan(40)
  await axe(page)
  await shot(page, 'log')

  // scrolled up as a line comes, before the browser has said so: it stays there
  const latest = page.getByRole('button', { name: 'Latest' })
  const count = () => log.getByRole('listitem').count()
  const before = await log.evaluate((list) => {
    list.addEventListener('scroll', (e) => e.stopImmediatePropagation(), { capture: true, once: true })
    list.scrollTop = 0
    return list.childElementCount
  })
  await expect.poll(count).toBeGreaterThan(before)
  await expect(latest).toBeVisible()
  expect(await log.evaluate((list) => list.scrollTop)).toBe(0)
  await latest.click()
  await expect(latest).toHaveCount(0)

  // a traceback is its last line, and stays open once it was opened
  const wrong = log.getByRole('listitem').filter({ hasText: 'The pretend tracker is slow' })
  await expect(wrong).toContainText('Upload Error: RuntimeError: The pretend tracker is slow')
  const trace = wrong.getByText('Traceback (most recent call last)')
  await expect(trace).toBeHidden()
  await wrong.getByText('Details').click()
  await log.evaluate((list) => (list.scrollTop = 0))
  await expect(latest).toBeVisible()
  const lines = await count()
  await expect.poll(count).toBeGreaterThan(lines + 1)
  expect(await log.evaluate((list) => list.scrollTop)).toBe(0)
  await expect(trace).toBeVisible()
  await shot(page, 'log-top')

  await latest.click()
  await expect(latest).toHaveCount(0)
  expect(await fromEnd()).toBeLessThan(40)
  await page.getByRole('button', { name: 'Stop the upload' }).click()
  await expect(page.getByText('The upload stopped before anything reached a tracker.')).toBeVisible()
  await page.request.delete(page.url().replace(/#.*/, `api/profiles/config/drafts/${page.url().split('/').pop()}`))
})

test('an upload is stopped, and another release can be started meanwhile', async ({ page }) => {
  await start(page, 'Phone')
  await ready(page)
  const waiting = page.url()
  await startAt(page, await more(page, 'Slow.2024.1080p.BluRay.x264-GRP.mkv'))
  await ready(page)
  const here = page.url()
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await confirmUpload(page)
  await expect(page.getByRole('button', { name: 'Stop the upload' })).toBeVisible()
  await axe(page)
  await shot(page, 'uploading')

  await page.goto('/#/upload')
  await expect(page.getByLabel('Release', { exact: true })).toBeVisible()
  await expect(page.getByText('A release you start now is worked out once that is done.')).toBeVisible()
  await shot(page, 'meanwhile')
  // the run is shown on its release's page, from the side menu too
  await page.getByRole('banner').getByRole('link', { name: 'The Movie (2024)' }).click()
  await expect(page).toHaveURL(here)

  // one that is ready already waits for its turn, and can be taken back
  expect(waiting).not.toBe(here)
  await page.goto(waiting)
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await confirmUpload(page)
  await expect(page.locator('#upload-plan')).toContainText('Waiting for its turn to upload.')
  await expect(page.locator('#upload-plan')).toContainText('It goes out by itself once The Movie (2024) is done')
  await axe(page)
  await shot(page, 'turn')
  await page.goto('/#/releases')
  await expect(page.getByRole('row').filter({ hasText: 'Phone' })).toContainText('next to upload')
  await shot(page, 'list')
  await page.goto(waiting)
  await page.getByRole('button', { name: 'Take back' }).click()
  await ready(page)
  await page.goto(here)

  await page.getByRole('button', { name: 'Stop the upload' }).click()
  await expect(page.getByText('The upload stopped before anything reached a tracker.')).toBeVisible()
  await expect(page.getByText('The upload was stopped when asked')).toHaveCount(1)
  await shot(page, 'stopped')
  await ready(page)
  await expect(now(page)).toHaveText('')
  expect(await sentTo(page, 'Slow')).toEqual([])
  expect(await sentTo(page, 'Phone')).toEqual([])
  await page.request.delete(waiting.replace(/#.*/, `api/profiles/config/drafts/${waiting.split('/').pop()}`))
})

test('an upload is cancelled at once', async ({ page }) => {
  await startAt(page, await more(page, 'Slow.Cancel.2024.1080p.BluRay.x264-GRP.mkv'))
  await ready(page)
  const here = page.url()
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  await confirmUpload(page)
  await expect(page.getByRole('button', { name: 'Stop the upload' })).toBeVisible()
  // pressed by accident, it goes on
  await page.getByRole('button', { name: 'Cancel now' }).click()
  await axe(page)
  await shot(page, 'cancel-asks')
  await page.getByRole('button', { name: 'Keep uploading' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Stop the upload' })).toBeEnabled()
  await page.getByRole('button', { name: 'Cancel now' }).click()
  await page.getByRole('button', { name: 'Cancel the upload' }).click()
  await expect(page.getByText('The upload stopped before anything reached a tracker.')).toBeVisible()
  await expect(page.getByText('The upload was cancelled')).toHaveCount(1)
  await shot(page, 'cancelled')
  await ready(page)
  expect(await sentTo(page, 'Slow.Cancel')).toEqual([])
  await page.request.delete(here.replace(/#.*/, `api/profiles/config/drafts/${here.split('/').pop()}`))
})
