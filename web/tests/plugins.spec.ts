import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

test('a repository is added, and its plugin installed, taken back and turned off', async ({ page, baseURL }) => {
  await page.goto('/#/settings/plugins')
  const row = page.getByRole('listitem').filter({ hasText: 'Example One' })

  await page.getByRole('tab', { name: 'Available' }).click()
  await page.getByRole('button', { name: 'Add a repository' }).click()
  const url = page.getByLabel('Address of its JSON file')
  await url.fill('http://example.com/plugins.json')
  await page.getByRole('button', { name: 'Add repository' }).click()
  await expect(page.getByRole('alert')).toContainText('https://')
  await url.fill(`${baseURL}/api/tests/plugins.json`)
  await page.getByRole('button', { name: 'Add repository' }).click()
  await expect(page.getByText('1 plugin, 1 NFO template', { exact: true })).toBeVisible()

  await page.getByRole('tab', { name: 'Available' }).click()
  await page.getByRole('button', { name: 'Install Example One' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('The first one')
  await dialog.getByRole('button', { name: 'Cancel' }).click()
  await expect(row).not.toContainText('At the next start')
  await page.getByRole('button', { name: 'Install Example One' }).click()
  await dialog.getByRole('button', { name: 'Install' }).click()
  await expect(row).toContainText('At the next start')
  await expect(page.getByText('happen when NfoForge is started again')).toBeVisible()

  await page.getByRole('tab', { name: 'Installed' }).click()
  await expect(row).toContainText('1.0 at the next start')
  await page.getByRole('button', { name: 'Take back the change to Example One' }).click()
  await expect(row).toHaveCount(0)
  await expect(page.getByText('happen when NfoForge is started again')).toHaveCount(0)

  await page.getByRole('tab', { name: 'Repositories' }).click()
  await page.getByRole('button', { name: 'Remove Test plugins' }).click()
  await expect(page.getByText('Its plugins stay installed.')).toBeVisible()
})

test('an update is told of in the menu, and the repositories can be read again', async ({ page, baseURL }) => {
  const url = `${baseURL}/api/tests/plugins.json`
  await page.request.post('/api/plugins/repositories', { data: { url } })
  let found = [{ id: 'example.one', name: 'Example One' }]
  await page.route('**/api/plugins/updates?*', (route) => route.fulfill({ json: found }))
  await page.goto('/')
  await page.getByRole('link', { name: '1 plugin update' }).click()
  await expect(page.getByRole('tab', { name: 'Available' })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByText('No updates for your plugins.')).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/plugin-updates.png` })

  found = []
  const read = page.waitForRequest('**/api/plugins/catalog?fresh=true')
  await page.getByRole('button', { name: 'Refresh' }).click()
  await read
  await expect(page.getByRole('link', { name: '1 plugin update' })).toHaveCount(0)
  await page.request.delete(`/api/plugins/repositories?url=${encodeURIComponent(url)}`)
})

test('a ZIP says what is in it before it is installed', async ({ page, request }) => {
  await page.goto('/#/settings/plugins')
  const picker = page.getByLabel('Plugin ZIP')
  await expect(page.getByRole('button', { name: 'Install from a ZIP…' })).toBeEnabled()
  await picker.setInputFiles({ name: 'bad.zip', mimeType: 'application/zip', buffer: Buffer.from('no') })
  await expect(page.getByRole('alert')).toContainText('not a readable zip')

  const zip = await (await request.get('/api/tests/plugin.zip')).body()
  await picker.setInputFiles({ name: 'one.zip', mimeType: 'application/zip', buffer: zip })
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('example.one')
  await dialog.getByRole('button', { name: 'Install' }).click()
  const change = page.getByRole('button', { name: /^Take back the change/ })
  await expect(change).toBeVisible()
  await change.click()
  await expect(change).toHaveCount(0)
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`the plugin pages are accessible and fit a phone, ${colorScheme}`, async ({ page, baseURL }) => {
    await page.emulateMedia({ colorScheme })
    await page.setViewportSize({ width: 420, height: 860 })
    await page.request.post('/api/plugins/repositories', { data: { url: `${baseURL}/api/tests/plugins.json` } })
    await page.goto('/#/settings/plugins')
    await page.addStyleTag({ content: '*, ::before, ::after { transition: none !important }' })
    for (const tab of ['Installed', 'Available', 'Repositories']) {
      await page.getByRole('tab', { name: tab }).click()
      await expect(page.getByText('Loading…')).toHaveCount(0)
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect(wide, `${tab} scrolls sideways`).toBeLessThanOrEqual(0)
      const { violations } = await new AxeBuilder({ page }).analyze()
      expect(violations.map((v) => `${tab}: ${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
      if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/plugins-${tab}-${colorScheme}.png` })
    }
  })
}

test('a template of a repository is read and added', async ({ page, baseURL }) => {
  const url = `${baseURL}/api/tests/plugins.json`
  await page.goto('/#/settings/template_settings')
  await page.getByRole('button', { name: 'From a repository' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('listitem').first()).toBeVisible()
  await page.request.post('/api/plugins/repositories', { data: { url } })
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'From a repository' }).click()
  await dialog.getByRole('button', { name: 'Look at Plain' }).click()
  await expect(dialog.getByLabel('Text of Plain')).toContainText('Only {{ title }}')
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/offered.png` })
  await dialog.getByLabel('Name it here').fill('basic')
  await dialog.getByRole('button', { name: 'Add it to my templates' }).click()
  await expect(dialog.getByRole('alert')).toContainText('already a template')
  await dialog.getByLabel('Name it here').fill('Plain')
  await dialog.getByRole('button', { name: 'Add it to my templates' }).click()
  await expect(page.getByRole('textbox', { name: 'Text of Plain' })).toHaveValue(/Only/)
  await page.request.delete('/api/profiles/config/templates/Plain')
  await page.request.delete(`/api/plugins/repositories?url=${encodeURIComponent(url)}`)
})

test("a plugin's own button asks first when it says so, and tells what it did", async ({ page }) => {
  const actions = [{ name: 'sign-out', label: 'Sign out', confirm: 'Forget the token?' }]
  const plugin = { id: 'example.one', name: 'Example One', version: '1.0', description: '', source: 'test' }
  await page.route('**/api/profiles/*/plugins', async (route) => {
    const json = await (await route.fetch()).json()
    json.enabled = true
    json.plugins = [{ ...plugin, status: 'loaded', provides: [], picked_for: [], problem: null, actions }]
    await route.fulfill({ json })
  })
  let ran = 0
  await page.route('**/plugins/example.one/actions/sign-out', (route) => {
    ran += 1
    return route.fulfill({ json: { message: 'Signed out.' } })
  })
  await page.goto('/#/settings/plugins')
  const row = page.getByRole('listitem').filter({ hasText: 'Example One' })
  const button = row.getByRole('button', { name: 'Sign out (Example One)' })
  await button.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Forget the token?')
  await dialog.getByRole('button', { name: 'Cancel' }).click()
  expect(ran).toBe(0)
  await button.click()
  await dialog.getByRole('button', { name: 'Sign out' }).click()
  await expect(row.getByRole('status')).toHaveText('Signed out.')
  expect(ran).toBe(1)
})
