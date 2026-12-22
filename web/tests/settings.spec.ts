import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { fresh } from '../playwright.config.ts'
import { record, start, ready } from './helpers.ts'

test('a first start is set up on the page', async ({ page }) => {
  await page.goto(`${fresh}/#/upload`)
  await expect(page.getByRole('heading', { name: 'Welcome to NfoForge' })).toBeVisible()
  await page.getByLabel('Bring my settings from an older NfoForge').check()
  await page.getByLabel('Folder it is in').fill('/nothing/here')
  await page.getByRole('button', { name: 'Set up NfoForge' }).click()
  await expect(page.getByRole('alert')).toContainText('No previous NfoForge installation')
  await page.getByLabel('Bring my settings from an older NfoForge').uncheck()
  await page.getByRole('button', { name: 'Set up NfoForge' }).click()
  await expect(page).toHaveURL(/#\/settings\/tracker$/)
  await page.goto(`${fresh}/#/upload`)
  await expect(page.getByLabel('Release', { exact: true })).toBeVisible()
})

test('a preset is made, used, changed and deleted', async ({ page }) => {
  await page.goto('/#/presets')
  await page.getByRole('button', { name: 'New preset' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Name', { exact: true }).fill('only one')
  await dialog.getByLabel('Aither').check()
  await dialog.getByRole('button', { name: 'Save preset' }).click()
  await expect(dialog).toBeHidden()

  await page.goto('/#/upload')
  await page.getByLabel('Preset').selectOption('only one')
  await expect(page.getByLabel('Aither')).toBeChecked()
  await expect(page.getByLabel('HUNO')).not.toBeChecked()

  await page.goto('/#/presets')
  await page.getByRole('button', { name: 'Change only one' }).click()
  await dialog.getByLabel('Name', { exact: true }).fill('renamed')
  await dialog.getByRole('button', { name: 'Save preset' }).click()
  await expect(page.getByText('renamed')).toBeVisible()
  await page.getByRole('button', { name: 'Delete renamed' }).click()
  await dialog.getByRole('button', { name: 'Delete preset' }).click()
  await expect(page.getByText('None yet.')).toBeVisible()
})

test('a template is made, previewed, renamed and deleted', async ({ page }) => {
  await page.goto('/#/settings/template_settings')
  await page.getByRole('button', { name: 'New template' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('textbox').first().fill('mine')
  await dialog.locator('button[type=submit]').click()
  await expect(dialog).toBeHidden()

  await page.getByLabel('Text of mine').fill('Hello {{ title }} {{ no_such_token }}')
  await page.getByRole('button', { name: 'Save template' }).click()
  await expect(page.getByRole('button', { name: 'Save template' })).toBeDisabled()
  await page.getByRole('button', { name: 'Preview' }).click()
  await expect(page.getByLabel('Preview of mine')).toContainText('Hello ')
  await expect(page.getByText('No such token')).toContainText('no_such_token')

  await page.getByRole('button', { name: 'Rename', exact: true }).click()
  await dialog.getByRole('textbox').first().fill('yours')
  await dialog.locator('button[type=submit]').click()
  await expect(page.getByLabel('Template', { exact: true })).toHaveValue('yours')
  await page.getByRole('button', { name: 'Delete', exact: true }).click()
  await dialog.getByRole('button', { name: /^Delete/ }).click()
  await expect(page.getByLabel('Template', { exact: true })).toHaveValue('basic')
})

test('the webhook is saved unseen and tested', async ({ page }) => {
  await page.goto('/#/settings/general')
  await page.getByLabel('Webhook for notifications').fill('https://hooks.example/secret-part')
  await expect(page.getByRole('button', { name: 'Send a test notification' })).toBeDisabled()
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await page.getByRole('button', { name: 'Send a test notification' }).click()
  await expect(page.getByText('Sent. It should be there now.')).toBeVisible()
  expect((await record(page)).notices.map((notice) => notice.event)).toContain('test')
  await page.reload()
  await expect(page.getByRole('button', { name: 'Send a test notification' })).toBeEnabled()
  expect(await page.content()).not.toContain('secret-part')
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`the pages are accessible and fit a phone, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme })
    await page.setViewportSize({ width: 420, height: 860 })
    await start(page, 'Phone')
    await ready(page)
    const release = new URL(page.url()).hash
    // a button caught on its way from disabled is paler than it will be
    await page.addStyleTag({ content: '*, ::before, ::after { transition: none !important }' })
    for (const at of [release, '#/upload', '#/releases', '#/presets', '#/settings/general', '#/settings/tracker']) {
      await page.goto(`/${at}`)
      await expect(page.getByText('Loading…')).toHaveCount(0)
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect(wide, `${at} scrolls sideways`).toBeLessThanOrEqual(0)
      const { violations } = await new AxeBuilder({ page }).analyze()
      expect(violations.map((v) => `${at}: ${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
    }
  })
}

test('the groups a tracker does not take are typed or pasted', async ({ page }) => {
  await page.goto('/#/settings/tracker')
  await page.locator('summary', { hasText: 'HUNO' }).click()
  const groups = page.locator('[id="setting-tracker.huno.banned_groups"]')
  await groups.fill('ABC, ')
  await expect(groups).toHaveValue('ABC, ') // not tidied while it is typed
  await groups.fill('ABC XY*\nGRPS')
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Save \d/ })).toHaveCount(0)
  await page.reload()
  await expect(page.getByText('Loading…')).toHaveCount(0)
  if (!(await groups.isVisible())) await page.locator('summary', { hasText: 'HUNO' }).click()
  await expect(groups).toHaveValue('ABC, XY*, GRPS')
  await groups.fill('')
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Save \d/ })).toHaveCount(0)
})

test('Radarr is tried with what is typed, before it is saved', async ({ page, baseURL }) => {
  await page.goto('/#/settings/libraries')
  await page.locator('summary', { hasText: 'Radarr' }).click()
  const radarr = page.locator('details', { hasText: 'Radarr' })
  await radarr.getByLabel('Address').fill(`${baseURL}/api/tests/radarr`)
  const test = page.getByRole('button', { name: 'Test Radarr' })
  await test.click()
  await expect(page.getByText('Enter its address and API key first')).toBeVisible()
  await radarr.getByLabel('API key').fill('a-key')
  await test.click()
  await expect(page.getByText('Radarr 5.1 answers.')).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/libraries.png` })
})
