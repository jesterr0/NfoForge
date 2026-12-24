import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { fileOf, record, start } from './helpers.ts'

const box = (page: Page, name: string) => page.getByRole('checkbox', { name: `Pick ${name}` })
const row = (page: Page, name: string) => page.getByRole('listitem').filter({ hasText: name })
const all = (page: Page) => page.getByRole('checkbox', { name: 'Pick all shown' })
const filter = (page: Page) => page.getByRole('searchbox', { name: 'Filter this folder' })

async function browse(page: Page) {
  const { media } = await record(page)
  await page.goto('/#/upload')
  await page.getByLabel('Release', { exact: true }).fill(media)
  await page.getByRole('button', { name: /Browse/ }).click()
  await expect(box(page, 'Bulk.One')).toBeVisible()
}

/** The left button held from one row to another, and let go only when asked. */
async function slide(page: Page, from: string, to: string) {
  await row(page, from).hover()
  await page.mouse.down()
  await row(page, to).hover()
}

test('sliding, Shift+click and the box at the top pick several', async ({ page }) => {
  await browse(page)
  // by name: Approve.One, Approve.Two, Broken, Bulk.One, Bulk.Two, Claim…
  await slide(page, 'Approve.One', 'Bulk.Two')
  await expect(page.getByText('5 picked')).toBeVisible()
  await row(page, 'Broken').hover() // back again
  await expect(page.getByText('3 picked')).toBeVisible()
  await page.mouse.up()
  await row(page, 'Claim').hover()
  await expect(page.getByText('3 picked')).toBeVisible()

  // from a ticked one it unticks
  await slide(page, 'Approve.Two', 'Broken')
  await page.mouse.up()
  await expect(page.getByText('1 picked')).toBeVisible()
  await expect(box(page, 'Approve.One')).toBeChecked()
  await expect(box(page, 'Broken')).not.toBeChecked()

  await box(page, 'Approve.One').click()
  await expect(box(page, 'Approve.One')).not.toBeChecked()
  await box(page, 'Approve.One').click()
  await box(page, 'Bulk.One').click({ modifiers: ['Shift'] })
  await expect(page.getByText('4 picked')).toBeVisible()
  await expect(box(page, 'Bulk.One')).toBeChecked()
  await expect(all(page)).toHaveJSProperty('indeterminate', true)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/browser.png` })
  expect((await new AxeBuilder({ page }).include('dialog').analyze()).violations).toEqual([])

  await page.getByRole('button', { name: 'Clear' }).click()
  await filter(page).fill('bulk mkv')
  await expect(page.getByRole('listitem').filter({ has: page.getByRole('checkbox') })).toHaveCount(2)
  await all(page).click()
  await expect(all(page)).toBeChecked()
  await page.getByRole('button', { name: 'Choose 2' }).click()
  await expect(page.getByLabel('Releases', { exact: true })).toHaveValue(/Bulk\.One/)
  await expect(page.getByLabel('Release 2', { exact: true })).toHaveValue(/Bulk\.Two/)
})

test('the keyboard does it all, and the folder is remembered', async ({ page }) => {
  await browse(page)
  await page.keyboard.press('/')
  await expect(filter(page)).toBeFocused()
  await page.keyboard.type('nothing like it')
  await expect(page.getByText('Nothing here matches')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(filter(page)).toHaveValue('')
  await page.keyboard.type('bulk')
  await page.keyboard.press('Enter')
  await expect(box(page, 'Bulk.One')).toBeFocused()
  await page.keyboard.press('Space')
  await expect(box(page, 'Bulk.One')).toBeChecked()
  await page.keyboard.press('Shift+ArrowDown')
  await expect(page.getByText('2 picked')).toBeVisible()
  await page.keyboard.press('Control+a')
  await expect(page.getByText('picked', { exact: false })).toHaveCount(0)

  await filter(page).fill('')
  await box(page, 'shots').focus()
  await page.keyboard.press('Enter')
  await expect(box(page, '1.png')).toBeFocused()
  await page.keyboard.press('Backspace')
  await expect(box(page, 'shots')).toBeFocused()

  await row(page, 'shots').getByRole('button').click()
  await expect(box(page, '1.png')).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByLabel('Release', { exact: true }).fill('')
  await page.getByRole('button', { name: /Browse/ }).click()
  await expect(box(page, '1.png')).toBeVisible()
})

test('a slow folder says so, holds everything back and can be left', async ({ page }) => {
  await browse(page)
  let go = () => {}
  const held = new Promise<void>((resolve) => (go = resolve))
  await page.route(/browse\?.*shots/, async (route) => {
    await held
    await route.continue()
  })
  const loading = page.getByRole('status').filter({ hasText: /Loading .*shots/ })
  const open = () => row(page, 'shots').getByRole('button').click()
  await open()
  await expect(loading).toBeVisible()
  for (const name of ['Home folder', 'Up', 'Go', 'Refresh', 'Recent and pinned folders'])
    await expect(page.getByRole('button', { name, exact: true })).toBeDisabled()
  await expect(filter(page)).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Choose', exact: true })).toBeDisabled()
  await expect(page.locator('dialog [aria-busy=true]')).toHaveAttribute('inert')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/browser-slow.png` })
  expect((await new AxeBuilder({ page }).include('dialog').analyze()).violations).toEqual([])

  await page.getByRole('button', { name: 'Stop' }).click()
  await expect(loading).toHaveCount(0)
  await expect(filter(page)).toBeEnabled()
  await expect(box(page, 'shots')).toBeFocused()

  await open()
  await expect(loading).toBeVisible()
  go()
  await expect(box(page, '1.png')).toBeVisible()
  await expect(loading).toHaveCount(0)
  await expect(box(page, '1.png')).toBeFocused()
})

test('a column sorts, and stays that way', async ({ page }) => {
  await browse(page)
  const names = page.getByRole('listitem').filter({ has: page.getByRole('checkbox') })
  await expect(names.nth(0)).toContainText('shots') // folders first
  await expect(names.nth(1)).toContainText('Approve.One')
  await page.getByRole('button', { name: 'Sort by name' }).click()
  await expect(names.nth(0)).toContainText('shots')
  await expect(names.nth(1)).toContainText('Start')
  await page.reload()
  await browse(page)
  await expect(names.nth(1)).toContainText('Start')
})

test('one path is picked with a click, and a folder opened with two', async ({ page }) => {
  const { media } = await record(page)
  await page.goto('/#/settings/general')
  await page
    .getByRole('button', { name: /Browse/ })
    .first()
    .click()
  await page.getByRole('textbox', { name: 'Folder', exact: true }).fill(media)
  await page.getByRole('button', { name: 'Go', exact: true }).click()
  const shots = row(page, 'shots').getByRole('button')
  await shots.click()
  await expect(page.getByRole('checkbox', { name: /^Pick/ })).toHaveCount(0)
  await expect(page.locator('dialog p.truncate')).toHaveText(/shots$/)
  await shots.dblclick()
  await expect(row(page, '1.png')).toBeVisible()
})

test('the list scrolls while the mouse is held at its edge', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 560 })
  await browse(page)
  await row(page, 'Approve.One').hover()
  await page.mouse.down()
  await page.getByRole('button', { name: 'Cancel' }).hover()
  await expect(page.getByText('16 picked')).toBeVisible()
  await expect(row(page, 'Start')).toBeInViewport()
  await page.mouse.up()
})

test('folders are pinned and those picked from come back', async ({ page }) => {
  await browse(page)
  const { media } = await record(page)
  const menu = page.getByRole('menu')
  await page.keyboard.press('Alt+r')
  await menu.getByRole('menuitem', { name: 'Pin this folder' }).click()
  await box(page, 'Bulk.One').click()
  await page.getByRole('button', { name: 'Choose 1' }).click()

  await page.getByRole('button', { name: /Browse/ }).click()
  await page.getByRole('button', { name: 'Home folder' }).click()
  await expect(box(page, 'Bulk.One')).toHaveCount(0)
  await page.getByRole('button', { name: 'Recent and pinned folders' }).click()
  await expect(menu.getByRole('menuitem', { name: media })).toHaveCount(2)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/folders.png` })
  // Esc closes the menu and not the browser
  await page.keyboard.press('Escape')
  await expect(menu).toHaveCount(0)
  await expect(filter(page)).toBeVisible()
  await page.keyboard.press('Alt+r')
  await menu.getByRole('group', { name: 'Pinned' }).getByRole('menuitem').click()
  await expect(box(page, 'Bulk.One')).toBeVisible()
  await page.keyboard.press('Alt+r')
  await menu.getByRole('menuitem', { name: 'Unpin this folder' }).click()
  await page.keyboard.press('Alt+r')
  await expect(menu.getByRole('group', { name: 'Pinned' })).toHaveCount(0)
})

test('what is already in NfoForge is marked and can be hidden', async ({ page }) => {
  await start(page, 'Listed')
  const id = page.url().split('/').pop()
  await browse(page)
  await expect(row(page, 'Listed')).toContainText('draft')
  await expect(row(page, 'Phone')).not.toContainText('draft')
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/marked.png` })
  await page.getByLabel('Hide what is already in NfoForge').check()
  await expect(row(page, 'Listed')).toHaveCount(0)
  await expect(row(page, 'Phone')).toBeVisible()
  await page.reload()
  await browse(page)
  await expect(row(page, 'Listed')).toHaveCount(0)
  await page.getByLabel('Hide what is already in NfoForge').uncheck()
  await expect(row(page, 'Listed')).toBeVisible()
  expect((await page.request.delete(`/api/profiles/config/drafts/${id}`)).ok()).toBe(true)
})

test('a pasted list becomes as many releases, without the quotes', async ({ page }) => {
  const paths = [await fileOf(page, 'Bulk.One'), await fileOf(page, 'Bulk.Two')]
  await page.goto('/#/upload')
  const paste = (text: string) =>
    page.locator('#upload-path-0').evaluate((field, text) => {
      const clipboardData = new DataTransfer()
      clipboardData.setData('text/plain', text)
      field.dispatchEvent(new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }))
    }, text)
  await paste(`"${paths[0]}"`)
  await expect(page.locator('#upload-path-0')).toHaveValue(paths[0])
  await page.locator('#upload-path-0').fill('')
  await paste(paths.map((path) => `"${path}"`).join('\r\n'))
  await expect(page.locator('#upload-path-0')).toHaveValue(paths[0])
  await expect(page.locator('#upload-path-1')).toHaveValue(paths[1])
})
