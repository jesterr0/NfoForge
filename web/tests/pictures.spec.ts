import { expect, test, type Page } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { ready, record, section, startAt, trackerRow } from './helpers.ts'

// Makes the pictures of docs/view/web-ui/web-ui.md, from the pretend server's data. Not a test, so it only runs with
// PICTURES set to a copy of Big Buck Bunny (https://download.blender.org/peach/), and needs FFmpeg:
//   PICTURES=BigBuckBunny.m4v npx playwright test pictures
const film = process.env.PICTURES ?? ''
const DOCS = '../docs/images/web-ui'
const NAME = 'Big.Buck.Bunny.2008.1080p.BluRay.DD5.1.x264-GRP'
const NFO = `{{ title }}

Video       : {{ video_codec }}, {{ resolution }}
Audio       : {{ audio_codec }} {{ audio_channel_s }}
Source      : {{ source }}

{% if release_notes %}
{{ release_notes }}
{% endif %}
`
const FFMPEG = ['-v', 'error', '-y']

test.skip(!film, 'PICTURES names no film')
test.use({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1.5 })

function makeRelease(folder: string): string {
  mkdirSync(`${folder}/screens`, { recursive: true })
  const file = `${folder}/${NAME}.mkv`
  const video = ['-vf', 'scale=1920:1080,setsar=1', '-c:v', 'libx264', '-preset', 'ultrafast']
  execFileSync('ffmpeg', [...FFMPEG, '-ss', '60', '-t', '10', '-i', film, ...video, '-c:a', 'ac3', '-ac', '6', file])
  for (const [at, second] of [75, 110, 172, 238, 330, 415].entries())
    execFileSync('ffmpeg', [
      ...FFMPEG,
      '-ss',
      `${second}`,
      '-i',
      film,
      '-frames:v',
      '1',
      `${folder}/screens/${at + 1}.png`,
    ])
  return file
}

async function setUp(page: Page): Promise<void> {
  const settings = '/api/profiles/config/settings'
  const { version } = await (await page.request.get(settings)).json()
  const saved = await page.request.put(settings, {
    data: { version, changes: { 'movie_management.mvr_enabled': true, 'image_hosts.image_box.enabled': true } },
  })
  expect(saved.ok()).toBe(true)
  const template = await (await page.request.get('/api/templates/basic')).json()
  await page.request.put('/api/templates/basic', { data: { text: NFO, version: template.version } })
}

async function picture(page: Page, name: string): Promise<void> {
  // the folders of whoever makes the pictures are nobody's business
  const { media } = await record(page)
  await page.evaluate(
    (sandbox) => {
      const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
      for (let text = texts.nextNode() as Text | null; text; text = texts.nextNode() as Text | null)
        if (text.data.includes(sandbox))
          text.data = text.data.replace(sandbox, '').replaceAll('\\', '/').replace('/media/..', '/data')
    },
    media.replace(/[\\/]media$/, ''),
  )
  await expect(page.locator('body')).not.toContainText('nfoforge-web-tests')
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
  await page.mouse.move(0, 0)
  await page.screenshot({ path: `${DOCS}/${name}.png`, animations: 'disabled' })
}

test('the pictures of the docs', async ({ page }) => {
  test.setTimeout(120_000)
  await setUp(page)
  const folder = `${(await record(page)).media}/../films`
  const file = makeRelease(folder)

  await page.goto('/#/upload')
  await page.getByLabel('Release', { exact: true }).fill(`/data/films/${NAME}.mkv`)
  await picture(page, 'upload')

  await startAt(page, file)
  await ready(page)
  const id = page.url().split('/').at(-1)!
  const changed = await page.request.patch(`/api/profiles/config/drafts/${id}`, {
    data: { screenshot_dir: `${folder}/screens` },
  })
  expect(changed.ok()).toBe(true)
  await expect(section(page, 'Presentation').getByRole('img').first()).toBeVisible()
  await ready(page)
  await picture(page, 'release')

  await section(page, 'Presentation').evaluate((part) => part.scrollIntoView())
  await picture(page, 'presentation')

  await trackerRow(page, 'Aither')
  await section(page, 'Trackers').evaluate((part) => part.scrollIntoView())
  await picture(page, 'trackers')

  await page.goto('/#/settings/template_settings')
  await expect(page.getByLabel('Text of basic')).toBeVisible()
  await picture(page, 'templates')
})
