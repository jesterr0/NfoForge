import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const release = {
  current: '2.0.1',
  latest: '999.0.0',
  url: 'https://github.com/jesterr0/NfoForge/releases',
  notes: '## Fixed\n- It',
  can_install: true,
  step: '',
  percent: null as number | null,
  error: '',
}

/** What the server says of the update, which the test changes as it goes. */
async function answers(page: Page) {
  const said = { ...release }
  await page.route('**/api/update?*', (route) => route.fulfill({ json: said }))
  await page.route('**/api/update/install', (route) => {
    said.step = 'downloading'
    said.percent = 40
    return route.fulfill({ json: said })
  })
  return said
}

test('a newer version is shown, and one that cannot be installed from here says so', async ({ page, request }) => {
  await request.post('/api/tests/new-version/999.0.0')
  await page.goto('/')
  await page.getByRole('button', { name: '999.0.0 is out' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('- It')
  await expect(dialog).toContainText("can't replace itself")
  await expect(dialog.getByRole('button', { name: 'Install and restart' })).toHaveCount(0)
  await request.post('/api/tests/new-version/0.0.1')
  await page.reload()
  await expect(page.getByRole('link', { name: 'Upload' })).toBeVisible()
  await expect(page.getByRole('button', { name: /is out/ })).toHaveCount(0)
})

test('it is installed, and the page of the new one is loaded', async ({ page }) => {
  const said = await answers(page)
  await page.goto('/')
  await page.getByRole('button', { name: '999.0.0 is out' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Install and restart' }).click()
  await expect(dialog.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '40')
  await expect(dialog.getByRole('button', { name: 'Install and restart' })).toBeDisabled()
  said.step = 'restarting'
  await expect(dialog.getByRole('status')).toHaveText('NfoForge is starting again')
  await page.route('**/api/health', (route) =>
    route.fulfill({ json: { status: 'ok', name: 'NfoForge', version: '999.0.0', started: 'another' } }),
  )
  Object.assign(said, { step: '', latest: null })
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('banner')).toContainText('999.0.0')
})

test('why it was not installed is said', async ({ page }) => {
  const said = await answers(page)
  await page.goto('/')
  await page.getByRole('button', { name: '999.0.0 is out' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Install and restart' }).click()
  await expect(dialog.getByRole('progressbar')).toBeVisible()
  Object.assign(said, { step: '', error: 'GitHub answered 503' })
  await expect(dialog.getByRole('alert')).toHaveText('GitHub answered 503')
  await expect(dialog.getByRole('button', { name: 'Install and restart' })).toBeEnabled()
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`it is accessible and fits a phone, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme })
    await page.setViewportSize({ width: 420, height: 860 })
    await answers(page)
    await page.goto('/')
    await page.addStyleTag({ content: '*, ::before, ::after { transition: none !important }' })
    await page.getByRole('button', { name: '999.0.0 is out' }).click()
    await page.getByRole('button', { name: 'Install and restart' }).click()
    await expect(page.getByRole('progressbar')).toBeVisible()
    const { violations } = await new AxeBuilder({ page }).analyze()
    expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/update-${colorScheme}.png` })
  })
}
