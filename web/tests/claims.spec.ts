import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { ready, start } from './helpers.ts'

const owner = async (page: Page, name: string) =>
  (await page.request.post(`/api/tests/enc0re?owner=${name}`)).json() as Promise<{ url: string }>

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
}

const shot = async (page: Page, name: string) => {
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${name}.png` })
}

test("a group's site is set up, a release claimed on it, and the claims listed", async ({ page }) => {
  const { url } = await owner(page, '')
  const menu = page.getByRole('link', { name: 'Claims', exact: true })
  await page.goto('/#/settings/enc0re')
  await expect(page.getByRole('button', { name: 'Enc0re', exact: true })).toBeVisible()
  await expect(menu).toHaveCount(0)
  await page.getByRole('button', { name: 'Enc0re', exact: true }).click()
  await page.getByLabel('Name', { exact: true }).fill('My Group')
  await page.getByLabel('Address').fill(url)
  await page.getByLabel('API token').fill('pt_writes')
  await page.getByRole('button', { name: 'Test My Group' }).click()
  await expect(page.getByText('You are ann of My Group.')).toBeVisible()
  await accessible(page)
  await shot(page, 'enc0re-settings')
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Sav(e \d|ing)/ })).toHaveCount(0)

  // somebody else has it, then nobody, then you
  await owner(page, 'bob')
  await start(page, 'Claim')
  await ready(page)
  const claims = page.getByRole('region', { name: 'Claims' })
  await expect(claims).toContainText('bob has claimed The Movie · 1080p on My Group until')
  await expect(claims.getByRole('button')).toHaveCount(0)
  await shot(page, 'enc0re-taken')
  await owner(page, '')
  await page.reload()
  await expect(claims).toContainText('Nobody has claimed The Movie · 1080p on My Group.')
  await claims.getByRole('button', { name: 'Claim it' }).click()
  await expect(claims).toContainText('You have claimed The Movie · 1080p on My Group until')
  await accessible(page)
  await shot(page, 'enc0re-mine')

  await menu.click()
  await expect(page.getByRole('heading', { name: 'Your claims' })).toBeVisible()
  await page.getByRole('button', { name: 'Renew The Movie' }).click()
  await expect(page.getByRole('button', { name: 'Renew The Movie' })).toBeEnabled()
  await expect(page.getByRole('link', { name: 'Wanted Show' })).toHaveAttribute(
    'href',
    'https://tracker.example/requests/1',
  )
  await expect(page.getByText('125,000 BON')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await accessible(page)
  await shot(page, 'enc0re-claims')

  // leave nothing for the other tests
  await page.goto('/#/settings/enc0re')
  await page.getByRole('button', { name: 'Remove My Group' }).click()
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Sav(e \d|ing)/ })).toHaveCount(0)
})
