import { expect, test, type Page } from '@playwright/test'
import { hasMarkup, readMarkup, webAddress } from '../src/lib/bbcode.ts'
import {
  confirmUpload,
  finalCheck,
  ready,
  record,
  section,
  sentTo,
  settledAxe,
  startAt,
  trackerRow,
} from './helpers.ts'

const shot = async (page: Page, name: string) => {
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${name}.png` })
}
const NFO = [
  '[center][color=#f5c70a][size=5]RELEASE INFO[/size][/color][/center]',
  'Source                  : Blu-ray (Thanks!)',
  'Video                   : AVC Video / 12.4 Mbps / 23.976 fps / High@L4.1',
  'Resolution              : 1920 x 1080 (1.778)',
  'Encoder                 : [color=#f5c70a]somebody[/color]',
  '',
  '[center][url=https://nfoforge.invalid/1.png][img]https://nfoforge.invalid/1.thumb.png[/img][/url][/center]',
  '[url=javascript:alert(1)]a script[/url] <script>document.title = "taken"</script>',
  '[b]not closed',
].join('\n')

async function accessible(page: Page) {
  const { violations } = await (await settledAxe(page)).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
}
const start = async (page: Page, release: string) => {
  const { media } = await record(page)
  await startAt(page, `${media.replace(/media$/, 'more')}/${release}.2024.1080p.BluRay.x264-GRP.mkv`)
}
const idOf = (page: Page) => page.url().split('/').at(-1)!

/** What the last upload of a release was told to say of itself. */
async function saidOf(page: Page, release: string) {
  const found = (await record(page)).uploads.filter((u) => u.release.startsWith(release)).at(-1)
  return (found as unknown as { options: unknown }).options
}

test('nothing goes out before the last look is confirmed, and what is changed there goes with it', async ({ page }) => {
  await start(page, 'Final.One')
  await ready(page)
  const at = `/api/profiles/config/drafts/${idOf(page)}`
  expect((await page.request.patch(at, { data: { trackers: ['BHD', 'ATH'] } })).ok()).toBe(true)
  await ready(page)
  const upload = page.getByRole('button', { name: 'Upload to 2 trackers' })
  await expect(section(page, 'Trackers').getByRole('checkbox', { name: 'BeyondHD', exact: true })).toBeChecked()
  await expect(upload).toBeEnabled()
  await upload.click()
  const check = finalCheck(page)
  await expect(check.getByRole('tab')).toHaveCount(2)
  await accessible(page)
  await shot(page, 'final-first')
  await check.getByRole('button', { name: 'Back' }).click()
  await expect(check).toHaveCount(0)
  await page.waitForTimeout(500)
  expect(await sentTo(page, 'Final.One')).toEqual([])

  await upload.click()
  await check.getByRole('tab', { name: /BeyondHD/ }).click()
  await check.getByLabel('Live release').selectOption('Draft')
  await check.getByLabel('Promo', { exact: true }).selectOption('50% Promo')
  await check.getByLabel('Anonymous').check()
  await expect(check.getByRole('tab', { name: /BeyondHD/ })).toContainText('50% Promo')
  await expect(check).toContainText('changed, Live in Settings')
  await shot(page, 'final-options')

  // kept with the release, and not in the profile
  await page.reload()
  await ready(page)
  await expect(section(page, 'Trackers')).toContainText('Draft, 50% Promo, Anonymous')
  const row = await trackerRow(page, 'BeyondHD')
  await expect(row.getByLabel('Promo', { exact: true })).toHaveValue('PROMO_50')
  await accessible(page)
  const trackers = await (await page.request.get('/api/profiles/config/trackers')).json()
  const bhd = trackers.find((one: { code: string }) => one.code === 'BHD')
  expect(bhd.options[0]).toMatchObject({ key: 'live_release', value: 'LIVE' })

  // typed and sent right away: the button waits for it
  await upload.click()
  await check.getByRole('tab', { name: /Aither/ }).click()
  await check.getByRole('button', { name: 'Text', exact: true }).click()
  await check.getByRole('textbox', { name: /^NFO/ }).fill('My own words')
  await confirmUpload(page)
  await expect(page.getByText('Uploaded to 2 trackers')).toBeVisible()
  const sent = (await record(page)).uploads.filter((u) => u.release.startsWith('Final.One'))
  expect(sent).toHaveLength(1)
  expect(sent[0].nfos.AITHER).toBe('My own words')
  expect(await saidOf(page, 'Final.One')).toEqual({
    BEYOND_HD: { live_release: 'DRAFT', promo: 'PROMO_50', anonymous: true },
  })
})

test('an option put back to what Settings says is no choice of its own any more', async ({ page }) => {
  await start(page, 'Final.Two')
  await ready(page)
  const row = await trackerRow(page, 'Aither')
  const given = async () =>
    (await (await page.request.get(`/api/profiles/config/drafts/${idOf(page)}`)).json()).request.tracker_options
  await row.getByLabel('Anonymous').check()
  await expect.poll(given).toEqual({ AITHER: { anonymous: true } })
  await row.getByLabel('Anonymous').uncheck()
  await expect.poll(given).toEqual({})
  const bad = await page.request.patch(`/api/profiles/config/drafts/${idOf(page)}`, {
    data: { tracker_options: { AITHER: { api_key: 'x' } } },
  })
  expect(bad.status()).toBe(422)
})

test('the NFO is drawn as a page would, with the screenshots here and nothing in it run', async ({ page }) => {
  await start(page, 'Final.Three')
  await ready(page)
  const { media } = await record(page)
  const at = `/api/profiles/config/drafts/${idOf(page)}`
  await page.request.patch(at, { data: { screenshot_dir: `${media}/shots`, tracker_hosts: { AITHER: 'Disabled' } } })
  await ready(page)
  const row = await trackerRow(page, 'Aither')
  const box = row.getByRole('textbox', { name: /^NFO/ })
  await box.fill(NFO)
  await box.blur()
  await expect(row).toContainText('NFO edited')
  await page.getByRole('button', { name: 'Upload to 2 trackers' }).click()
  const check = finalCheck(page)
  await check.getByRole('tab', { name: /HUNO/ }).click()
  await expect(check).toContainText('No image host is picked for it, so it gets no screenshots.')
  await check.getByRole('tab', { name: /Aither/ }).click()
  const nfo = check.getByRole('region', { name: 'NFO for Aither, as a page' })
  await expect(nfo.getByText('RELEASE INFO')).toHaveCSS('color', 'rgb(245, 199, 10)')
  await expect(nfo.getByText('RELEASE INFO').locator('xpath=ancestor::div[1]')).toHaveCSS('text-align', 'center')
  const picture = nfo.getByRole('img')
  await expect(picture).toHaveAttribute('src', /files\/picked\/1\.png/)
  await picture.scrollIntoViewIfNeeded()
  await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
  await expect(nfo).toContainText('<script>')
  await expect(nfo).toContainText('[b]not closed')
  await expect(nfo.getByRole('link', { name: 'a script' })).toHaveCount(0)
  await expect(page).not.toHaveTitle('taken')
  await expect(nfo).toContainText('Source                  : Blu-ray', { useInnerText: true })
  await accessible(page)
  for (const scheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: scheme })
    await page.waitForTimeout(300)
    await shot(page, `final-preview-${scheme}`)
  }
  await page.setViewportSize({ width: 360, height: 740 })
  await expect(check.getByRole('button', { name: /^Upload to/ })).toBeInViewport({ ratio: 1 })
  expect(await check.evaluate((dialog) => dialog.scrollWidth <= dialog.clientWidth)).toBe(true)
  await shot(page, 'final-phone')
  await accessible(page)
})

test('BBCode is read into a tree, whatever is wrong with it', () => {
  expect(readMarkup('a [b]c[/b]')).toEqual(['a ', { tag: 'b', arg: '', children: ['c'] }])
  expect(readMarkup('[b][i]x[/b]y')).toEqual([{ tag: 'b', arg: '', children: ['[i]x'] }, 'y'])
  expect(readMarkup('[/b] [Main] [img]oops')).toEqual(['[/b] [Main] [img]oops'])
  expect(readMarkup('[code][b]x[/b][/code]')).toEqual([{ tag: 'code', arg: '', children: ['[b]x[/b]'] }])
  expect(readMarkup('[list][*]a[*][b]c[/b][/list]')).toEqual([
    {
      tag: 'list',
      arg: '',
      children: [
        { tag: '*', arg: '', children: ['a'] },
        { tag: '*', arg: '', children: [{ tag: 'b', arg: '', children: ['c'] }] },
      ],
    },
  ])
  expect(readMarkup('[url="https://a.b/"]x[/url]')).toEqual([{ tag: 'url', arg: 'https://a.b/', children: ['x'] }])
  expect(hasMarkup(readMarkup('Video [x264] : 1080p'))).toBe(false)
  // neither deep nor long ones take the page down
  const started = Date.now()
  readMarkup('[b]'.repeat(20_000))
  readMarkup('[img]'.repeat(20_000))
  expect(Date.now() - started).toBeLessThan(5000)
  expect(webAddress('javascript:alert(1)')).toBeNull()
  expect(webAddress('https://example.com/a b')).toBe('https://example.com/a%20b')
})
