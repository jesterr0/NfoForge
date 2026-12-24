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

test('a profile is made, copied, opened and deleted', async ({ page }) => {
  await page.goto('/#/settings/profiles')
  const list = page.getByRole('list', { name: 'Profiles' })
  await expect(list.getByRole('listitem')).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Delete config' })).toHaveCount(0)
  const dialog = page.getByRole('dialog')
  await page.getByRole('button', { name: 'Copy config' }).click()
  await dialog.getByLabel('Name').fill('config')
  await dialog.getByRole('button', { name: 'Copy', exact: true }).click()
  await expect(dialog.getByRole('alert')).toContainText('already a profile')
  await dialog.getByLabel('Name').fill('second')
  await dialog.getByRole('button', { name: 'Copy', exact: true }).click()
  await expect(dialog).toBeHidden()
  // the new one is open
  await expect(page.getByRole('combobox', { name: 'Profile', exact: true })).toHaveValue('second')
  await expect(list.getByRole('listitem').filter({ hasText: 'second' })).toContainText('open now')
  await page.getByRole('button', { name: 'Delete second' }).click()
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(list.getByRole('listitem')).toHaveCount(1)
  await expect(list).toContainText('open now')
})

test('what a setting needs is said beside it, and the credits are there', async ({ page }) => {
  await page.goto('/#/settings/tracker')
  await page.getByRole('searchbox', { name: 'Find a setting' }).fill('cookie')
  await expect(page.getByLabel('Session cookie')).toHaveAccessibleDescription(/copy the Cookie request header/)
  await page.getByRole('link', { name: 'About', exact: true }).click()
  for (const name of ['TMDB', 'TheTVDB']) {
    const logo = page.getByRole('img', { name, exact: true })
    await expect.poll(() => logo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
    await expect(page.getByRole('link', { name, exact: true })).toBeVisible()
  }
  await expect(page.getByText(/^Version /)).toBeVisible()
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/about.png` })
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => v.id)).toEqual([])
})

test('a torrent client is tested before it is saved', async ({ page }) => {
  await page.goto('/#/settings/torrent_client')
  await page.getByText('Deluge', { exact: true }).click()
  await page.getByRole('button', { name: 'Test Deluge' }).click()
  await expect(page.getByText('Host and password must be defined')).toBeVisible()
  // what was said is about another password then
  await page.locator('details[open]').getByLabel('Password').fill('typed')
  await expect(page.getByText('Host and password must be defined')).toBeHidden()
  await page.getByRole('button', { name: 'Discard' }).click()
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
  await expect(page.getByRole('button', { name: /^Sav(e \d|ing)/ })).toHaveCount(0)
  await page.reload()
  await expect(page.getByText('Loading…')).toHaveCount(0)
  if (!(await groups.isVisible())) await page.locator('summary', { hasText: 'HUNO' }).click()
  await expect(groups).toHaveValue('ABC, XY*, GRPS')
  await groups.fill('')
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Sav(e \d|ing)/ })).toHaveCount(0)
})

test('Radarr is tried with what is typed, before it is saved', async ({ page, baseURL }) => {
  await page.goto('/#/settings/libraries')
  await page.getByRole('button', { name: 'Radarr', exact: true }).click()
  const radarr = page.getByRole('listitem').filter({ has: page.getByLabel('Address') })
  await expect(radarr.getByLabel('Address')).toBeFocused()
  await radarr.getByLabel('Address').fill(`${baseURL}/tests/radarr`)
  const test = page.getByRole('button', { name: 'Test Radarr', exact: true })
  await test.click()
  await expect(page.getByText('Enter its address and API key first')).toBeVisible()
  await radarr.getByLabel('API key').fill('a-key')
  await test.click()
  await expect(page.getByText('Radarr 5.1 answers.')).toBeVisible()
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])

  // a second one, kept beside the first with a key of its own
  await page.getByRole('button', { name: 'Radarr', exact: true }).click()
  await radarr.nth(1).getByLabel('Name').fill('Radarr 4K')
  await radarr.nth(1).getByLabel('Address').fill('http://localhost:7879')
  await radarr.nth(1).getByLabel('API key').fill('another-key')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/libraries.png` })
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Sav(e \d|ing)/ })).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('checkbox', { name: 'Radarr 4K' })).toBeChecked()
  expect(await page.content()).not.toContain('another-key')
  // tested with the key it is saved with
  await test.click()
  await expect(page.getByText('Radarr 5.1 answers.')).toBeVisible()
  await page.getByRole('button', { name: 'Remove Radarr 4K' }).click()
  await page.getByRole('button', { name: 'Remove Radarr', exact: true }).click()
  await page.getByRole('button', { name: 'Save 1 change' }).click()
  await expect(page.getByRole('button', { name: /^Sav(e \d|ing)/ })).toHaveCount(0)
})

test('a template is written over the whole window, and Esc brings the page back', async ({ page }) => {
  await page.goto('/#/settings/template_settings')
  const text = page.getByLabel('Text of basic')
  const small = (await text.boundingBox())!
  await page.getByRole('button', { name: 'Fill the window' }).click()
  const large = (await text.boundingBox())!
  expect(large.width).toBeGreaterThan(small.width + 200)
  expect(large.height).toBeGreaterThan(small.height + 100)
  const card = (await page.getByRole('region', { name: 'NFO templates' }).boundingBox())!
  expect(card).toEqual({ x: 0, y: 0, width: 1280, height: 900 })
  const menu = page.locator('header', { has: page.getByRole('navigation', { name: 'Pages' }) })
  await expect(menu).toHaveAttribute('inert') // what is behind it is out of reach
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id} ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/template-full.png` })

  // a dialog over it is what Esc closes first
  await page.getByRole('button', { name: 'Copy', exact: true }).click()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Back to the page' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(menu).not.toHaveAttribute('inert')
  expect((await text.boundingBox())!.width).toBeCloseTo(small.width, 0)
})

test('every page fills the window, and is in the middle of a very wide one', async ({ page }) => {
  for (const width of [1557, 2560]) {
    await page.setViewportSize({ width, height: 720 })
    for (const at of ['upload', 'releases', 'presets', 'settings/watch_folder', 'settings/template_settings']) {
      await page.goto(`/#/${at}`)
      await expect(page.getByText('Loading…')).toHaveCount(0)
      const menu = (await page.locator('header').first().boundingBox())!
      const title = (await page.getByRole('heading', { level: 1 }).boundingBox())!
      // whatever has a border and reaches furthest right: a card, or a list
      const edge = await page
        .locator('main *')
        .evaluateAll((all) =>
          Math.max(
            ...all
              .filter((el) => parseFloat(getComputedStyle(el).borderRightWidth) > 0)
              .map((el) => el.getBoundingClientRect().right),
          ),
        )
      const [left, right] = [title.x - menu.width, width - edge]
      // the scroll bar of a long page is on the right
      expect(Math.abs(right - left), `${at} at ${width}`).toBeLessThanOrEqual(18)
      if (width === 1557) expect(left).toBeLessThanOrEqual(24)
      if (process.env.SHOTS)
        await page.screenshot({ path: `${process.env.SHOTS}/wide-${width}-${at.replace('/', '-')}.png` })
    }
  }
})

test('the trackers to upload to stand in columns', async ({ page }) => {
  await page.goto('/#/upload')
  await page.getByRole('button', { name: /^Show \d+ not set up/ }).click()
  for (const width of [1557, 420]) {
    await page.setViewportSize({ width, height: 720 })
    const boxes = page.getByRole('group', { name: 'Trackers' }).getByRole('checkbox')
    const places = await boxes.evaluateAll((all) => all.map((el) => el.getBoundingClientRect()).map((r) => [r.x, r.y]))
    const columns = new Set(places.map(([x]) => Math.round(x))).size
    const rows = new Set(places.map(([, y]) => Math.round(y))).size
    expect(places.length).toBeGreaterThan(10)
    expect(rows).toBe(Math.ceil(places.length / columns))
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/trackers-${width}.png` })
  }
})

test('the list of sections fits, and a checkbox stands before its name', async ({ page }) => {
  await page.setViewportSize({ width: 1550, height: 720 })
  await page.goto('/#/settings/watch_folder')
  await expect(page.getByText('Loading…')).toHaveCount(0)
  const nav = page.getByRole('navigation', { name: 'Settings sections' })
  await expect(nav.getByRole('link', { name: 'Appearance' })).toBeInViewport()
  expect(await nav.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(0)
  const box = page.getByRole('checkbox').first()
  const name = page.locator(`label[for="${await box.getAttribute('id')}"]`)
  const [left, right] = [(await box.boundingBox())!, (await name.boundingBox())!]
  expect(right.x - (left.x + left.width)).toBeLessThan(16)
  if (process.env.SHOTS)
    for (const at of [
      'watch_folder',
      'dependencies',
      'general',
      'template_settings',
      'movie_management',
      'libraries',
    ]) {
      await page.goto(`/#/settings/${at}`)
      await page.waitForTimeout(400)
      await page.screenshot({ path: `${process.env.SHOTS}/settings-${at}.png` })
    }
})
