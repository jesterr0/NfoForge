import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

test('a key is made, shown once and removed', async ({ page }) => {
  await page.goto('/#/settings/access')
  await page.getByRole('button', { name: 'Make a key' }).click()
  const key = await page.getByLabel('Your key').inputValue()
  expect(key.length).toBeGreaterThan(30)
  await page.reload()
  await expect(page.getByText('There is a key.')).toBeVisible()
  expect(await page.content()).not.toContain(key)
  await page.getByRole('button', { name: 'Remove it' }).click()
  await expect(page.getByText('There is no key yet.')).toBeVisible()
})

test('a backup is saved, looked at and brought back', async ({ page }) => {
  await page.goto('/#/settings/backup')
  const saving = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Save a backup' }).click()
  const file = await (await saving).path()
  await page.getByLabel('Backup ZIP').setInputFiles({
    name: 'mine.zip',
    mimeType: 'application/zip',
    buffer: await import('node:fs/promises').then((fs) => fs.readFile(file)),
  })
  await expect(page.getByText('mine.zip')).toContainText('without credentials')
  await page.getByLabel('Keep what is here').check()
  await expect(page.getByText('left out, you have one')).toHaveCount(1)
  await page.getByRole('button', { name: 'Bring it back' }).click()
  await expect(page.getByText('config -- skipped')).toBeVisible()
})

test('the log is shown and a report made', async ({ page }) => {
  await page.goto('/#/settings/logs')
  await expect(page.getByLabel('Lines of the log')).toContainText('NfoForge v')
  await page.getByRole('button', { name: 'Copy a report' }).click()
  await expect(page.getByLabel('The report')).toHaveValue(/Profile check:/)
  await expect(page.getByLabel('The report')).not.toHaveValue(/not-a-real-key/)
})

test('storage says what there is', async ({ page }) => {
  await page.goto('/#/settings/backup')
  await expect(page.getByRole('rowheader', { name: 'Finished releases' })).toBeVisible()
  await page.getByLabel('Clear what has not changed for').fill('7')
  await expect(page.getByRole('columnheader', { name: 'Older than 7 days' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Nothing to clear' })).toBeDisabled()
})

test('a browser that is not logged in is shown the login', async ({ page }) => {
  await page.route('**/api/auth/status', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), required: true } })
  })
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible()
})

test('no login is warned of only when others can reach the page', async ({ page }) => {
  await page.goto('/#/settings/logs')
  await expect(page.getByLabel('Lines of the log')).toBeVisible()
  await expect(page.getByText('No login is set.')).toHaveCount(0)
  await page.route('**/api/auth/status', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), listening_locally: false } })
  })
  await page.reload()
  await page.getByRole('link', { name: 'Set a login' }).click()
  await expect(page).toHaveURL(/#\/settings\/access$/)
  await page.getByRole('button', { name: "Don't show again" }).click()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
  await expect(page.getByText('No login is set.')).toHaveCount(0)
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`the new pages can be read, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme })
    for (const at of ['access', 'backup', 'logs']) {
      await page.goto(`/#/settings/${at}`)
      await expect(page.getByText('Loading…')).toHaveCount(0)
      const { violations } = await new AxeBuilder({ page }).analyze()
      expect.soft(violations.map((v) => `${at}: ${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
      await page.setViewportSize({ width: 420, height: 860 })
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect.soft(wide, at).toBeLessThanOrEqual(0)
      if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${at}-${colorScheme}.png` })
      await page.setViewportSize({ width: 1280, height: 900 })
    }
  })
}
