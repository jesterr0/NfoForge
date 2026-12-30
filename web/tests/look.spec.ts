import { expect, test } from '@playwright/test'
import { settledAxe } from './helpers.ts'

const PALETTES = ['Forge', 'Gold', 'Indigo', 'Ocean', 'Forest', 'Ember', 'Rose', 'Slate']

const PLAIN = { mode: 'system', palette: 'forge', density: 'default', corners: 'default', accent: null, black: false }
const LOOK = '/api/profiles/config/appearance'

// it is in the profile, which the other tests use too
test.afterEach(async ({ page }) => {
  await page.request.put(LOOK, { data: PLAIN })
})

for (const colorScheme of ['light', 'dark'] as const) {
  test(`every palette can be read, ${colorScheme}`, async ({ page }) => {
    // 24 pages, each checked
    test.slow()
    await page.emulateMedia({ colorScheme })
    for (const palette of PALETTES) {
      await page.goto('/#/settings/appearance')
      await page.getByRole('radio', { name: palette }).check()
      await page.addStyleTag({ content: '*, ::before, ::after { transition: none !important }' })
      for (const at of ['appearance', 'plugins', 'tracker']) {
        await page.goto(`/#/settings/${at}`)
        await expect(page.getByText('Loading…')).toHaveCount(0)
        const { violations } = await (await settledAxe(page)).analyze()
        expect
          .soft(
            violations.map(
              (v) => `${palette} ${at}: ${v.id} ${v.nodes.map((n) => n.target + ' ' + n.any[0]?.message).join(' ')}`,
            ),
          )
          .toEqual([])
        if (process.env.SHOTS && at === 'appearance')
          await page.screenshot({ path: `${process.env.SHOTS}/look-${palette}-${colorScheme}.png` })
      }
    }
  })
}

test('the look is kept in the profile and can be put back', async ({ page, browser }) => {
  await page.goto('/#/settings/appearance')
  const root = page.locator('html')
  await page.getByRole('radio', { name: 'Ocean' }).check()
  await page.getByRole('radio', { name: 'Dark', exact: true }).check({ force: true })
  await page.getByRole('radio', { name: 'Compact' }).check({ force: true })
  await page.getByRole('radio', { name: 'Sharp' }).check({ force: true })
  await page.getByLabel('Accent color').fill('#ffee00')
  const saved = async () => (await (await page.request.get(LOOK)).json()).look
  await expect.poll(saved).toMatchObject({ mode: 'dark', palette: 'ocean', corners: 'sharp', accent: '#ffee00' })
  await page.reload()
  await expect(root).toHaveAttribute('data-palette', 'ocean')
  await expect(root).toHaveClass(/dark/)
  await expect(root).toHaveAttribute('style', /font-size: 90%/)
  await expect(root).toHaveAttribute('style', /--primary: #ffee00/)
  await expect(root).toHaveAttribute('style', /--primary-foreground: #000000/)
  await expect(page.getByRole('radio', { name: 'Sharp' })).toBeChecked()
  const other = await browser.newPage()
  await other.goto(page.url())
  await expect(other.locator('html')).toHaveAttribute('data-palette', 'ocean')
  await expect(other.locator('html')).toHaveClass(/dark/)
  await other.close()
  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(root).not.toHaveAttribute('style', /--primary/)
  await expect(root).toHaveAttribute('data-palette', 'forge')
  await expect.poll(saved).toMatchObject({ mode: 'system', palette: 'forge' })
  await page.setViewportSize({ width: 420, height: 860 })
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(wide).toBeLessThanOrEqual(0)
})

test('a look chosen before profiles kept it becomes the profile’s, once', async ({ page }) => {
  // the profile has one by now: as if it had none
  let look: unknown = null
  const saved: unknown[] = []
  await page.route(`**${LOOK}`, async (route) => {
    if (route.request().method() === 'PUT') saved.push((look = route.request().postDataJSON()))
    await route.fulfill({ json: { look } })
  })
  await page.addInitScript(() => localStorage.setItem('nfoforge.appearance', '{"palette":"forest"}'))
  await page.goto('/#/settings/appearance')
  await expect.poll(() => saved).toEqual([{ ...PLAIN, palette: 'forest' }])
  look = null
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-palette', 'forge')
  expect(saved).toHaveLength(1)
})

test('a look picked while settings are being changed does not stop them being saved', async ({ page }) => {
  await page.goto('/#/settings/general')
  const timeout = page.getByLabel('Timeout')
  const before = await timeout.inputValue()
  await timeout.fill(String(Number(before) + 1))
  await page.getByRole('button', { name: /^Theme:/ }).click()
  const read = page.waitForResponse((r) => r.url().endsWith('/config/settings') && r.request().method() === 'GET')
  await page.getByRole('menuitemradio', { name: 'Dark' }).click()
  await read
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByText('Saved 1 setting')).toBeVisible()
  await timeout.fill(before)
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: 'Save 1 change' })).toBeHidden()
})

test('what is not saved outlives a reload without asking, but a password is not stored', async ({ page }) => {
  let asked = false
  page.on('dialog', (dialog) => {
    asked = true
    void dialog.accept()
  })
  await page.goto('/#/settings/general')
  await page.getByLabel('Webhook for notifications').fill('https://hooks.example/very-secret')
  await page.goto('/#/settings/movie_management')
  const box = page.getByRole('textbox').nth(1)
  await box.fill('kept over a reload')
  await expect(page.getByRole('button', { name: 'Save 2 changes' })).toBeVisible()
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain('very-secret')
  await page.reload()
  await expect(box).toHaveValue('kept over a reload')
  await expect(page.getByRole('button', { name: 'Save 1 change' })).toBeVisible()
  await page.getByRole('button', { name: 'Discard' }).click()
  await page.reload()
  await expect(box).not.toHaveValue('kept over a reload')
  expect(asked).toBe(false)
})

test('a tooltip and a field that is missing are shown in the page’s own style', async ({ page }) => {
  await page.goto('/#/settings/plugins')
  await page.getByRole('tab', { name: 'Repositories' }).click()
  await page.getByRole('button', { name: 'Add repository' }).click()
  const bubble = page.locator('[popover][role=tooltip]')
  const url = page.getByLabel('Address of its JSON file')
  await expect(bubble).toBeVisible()
  await expect(url).toBeFocused()
  await expect(url).toHaveAttribute('aria-invalid', 'true')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/bubble.png` })
  await url.fill('h')
  await expect(bubble).toBeHidden()
  await expect(url).not.toHaveAttribute('aria-invalid', 'true')

  // over a dialog too
  await page.goto('/#/upload')
  await page
    .getByRole('button', { name: /Browse/ })
    .first()
    .click()
  const home = page.getByRole('button', { name: 'Home folder' })
  await home.hover()
  await expect(bubble).toHaveText('Home folder')
  await expect(home).not.toHaveAttribute('title')
  await page.getByRole('button', { name: 'Cancel' }).hover()
  await expect(bubble).toBeHidden()
  await expect(home).toHaveAttribute('title', 'Home folder')
})

test('a template changed elsewhere is not written over by an older draft of it', async ({ page }) => {
  await page.goto('/#/settings/template_settings')
  const text = page.getByLabel('Text of basic')
  const before = await text.inputValue()
  await text.fill(`${before}mine`)
  const { version } = await (await page.request.get('/api/templates/basic')).json()
  await page.request.put('/api/templates/basic', { data: { text: `${before}theirs`, version } })
  await page.reload()
  await expect(text).toHaveValue(`${before}mine`)
  await page.getByRole('button', { name: 'Save template' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  const now = await (await page.request.get('/api/templates/basic')).json()
  expect(now.text).toBe(`${before}theirs`)
  await page.request.put('/api/templates/basic', { data: { text: before, version: now.version } })
})
