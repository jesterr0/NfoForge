import { expect, test, type Page } from '@playwright/test'
import { fold, ready, record, startAt } from './helpers.ts'

// An address that led somewhere once: an old run, a deleted release.

const idOf = (page: Page) => decodeURIComponent(page.url().split('/').at(-1)!)
const start = async (page: Page, name: string) =>
  startAt(page, `${(await record(page)).media}/../more/${name}.2024.1080p.BluRay.x264-GRP.mkv`)
const draftUrl = async (page: Page) => {
  const { profiles } = await (await page.request.get('/api/profiles')).json()
  return `/api/profiles/${encodeURIComponent(profiles[0])}/drafts/${encodeURIComponent(idOf(page))}`
}

test('the address of a run from before a restart leads to the Upload page', async ({ page }) => {
  await page.goto('/#/claims')
  await page.goto('/#/upload/long-gone')
  await expect(page.getByText('That upload is not there any more')).toBeVisible()
  await expect(page).toHaveURL(/#\/upload$/)
  await expect(page.getByLabel('Release', { exact: true })).toBeVisible()
  // and Back does not lead to it again
  await page.goBack()
  await expect(page).toHaveURL(/#\/claims$/)
})

test('the address of a deleted release leads to the list', async ({ page }) => {
  await start(page, 'Gone')
  await ready(page)
  const old = page.url()
  expect((await page.request.delete(await draftUrl(page))).ok()).toBe(true)
  await page.goto('/#/upload')
  await page.goto(old)
  await expect(page.getByText('That release is not there any more')).toBeVisible()
  await expect(page).toHaveURL(/#\/releases$/)
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('a release deleted in another window does not stay open', async ({ page }) => {
  await start(page, 'Gone.Elsewhere')
  await ready(page)
  expect((await page.request.delete(await draftUrl(page))).ok()).toBe(true)
  await expect(page.getByText('That release is not there any more')).toBeVisible()
  await expect(page).toHaveURL(/#\/releases$/)
})

test('a server that fails for a moment does not lead away from a release', async ({ page }) => {
  await start(page, 'Gone.Not')
  await ready(page)
  const old = page.url()
  await page.route('**/api/profiles/*/drafts/*', (route) => route.fulfill({ status: 503, json: { detail: 'Busy' } }))
  await page.reload()
  await expect(page.getByRole('alert')).toContainText('Busy')
  expect(page.url()).toBe(old)
  await page.unroute('**/api/profiles/*/drafts/*')
  await page.request.delete(await draftUrl(page))
})

test('a release whose upload a restart cut off shows that once the server is back', async ({ page }) => {
  await start(page, 'Gone.Cut.Off')
  await ready(page)
  const old = page.url()
  // while the server is away the page stays as it is
  await page.route('**/stream?*', (route) => route.fulfill({ status: 503 }))
  await page.reload()
  await expect(page.getByText('Reconnecting to the server')).toBeVisible()
  await ready(page)
  await page.request.post(`/api/tests/cut-off/${encodeURIComponent(idOf(page))}`)
  await expect(page.getByRole('group', { name: 'Tick the ones that have it' })).toBeVisible()
  expect(page.url()).toBe(old)
})

test('an open release goes on with the server once that was restarted', async ({ page }) => {
  await start(page, 'Gone.Back')
  await ready(page)
  const url = await draftUrl(page)
  const note = (text: string) => page.request.patch(url, { data: { release_notes: text } })
  // the page has seen more changes than the draft has after the restart
  for (let i = 0; i < 20; i++) await note(`Before ${i}`)
  await ready(page)
  await page.route('**/stream?*', (route) => route.fulfill({ status: 503 }))
  await page.reload()
  const notes = (await fold(page, 'Notes')).getByLabel('Release notes')
  await expect(notes).toHaveValue('Before 19')
  await expect(page.getByText('Reconnecting to the server')).toBeVisible()

  await page.request.post(`/api/tests/reopen/${encodeURIComponent(idOf(page))}`)
  await page.unroute('**/stream?*')
  await expect(page.getByText('Reconnecting to the server')).toBeHidden()
  expect((await note('After')).ok()).toBe(true)
  await expect(notes).toHaveValue('After')
  await ready(page)
})
