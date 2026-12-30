/**
 * The main journey of a new user, plus the admin's system view, with an
 * accessibility scan of each screen. Talks to a real API; nothing external
 * (no job boards, no email) is contacted.
 */
import AxeBuilder from '@axe-core/playwright'
import { type APIRequestContext, type Page, expect, test } from '@playwright/test'

const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL ?? 'admin@example.com'
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? 'e2e-admin-passphrase'
const USER_PASSWORD = 'a-long-e2e-passphrase'

/** Fails on serious or critical WCAG A/AA problems; lists them so the failure is readable. */
async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  const serious = results.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical')
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([])
}

async function inviteLink(request: APIRequestContext, email: string): Promise<string> {
  const login = await request.post('/api/v1/auth/login', { data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD } })
  expect(login.ok()).toBeTruthy()
  const { access_token: token } = await login.json()
  const invitation = await request.post('/api/v1/admin/invitations', {
    data: { email },
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(invitation.status()).toBe(201)
  const { invite_link: link } = await invitation.json()
  const url = new URL(link)
  return `${url.pathname}${url.search}`
}

async function openFromNavigation(page: Page, name: string) {
  // On phones the navigation sits behind the menu button.
  const menu = page.getByRole('button', { name: 'Open navigation' })
  if (await menu.isVisible()) await menu.click()
  await page.getByRole('complementary', { name: 'Main navigation' }).getByRole('link', { name }).click()
}

test('a new user signs up, sets automation, exports and deletes their data', async ({ page, request }, testInfo) => {
  const email = `e2e-${testInfo.project.name}-${Date.now()}@example.com`
  await page.goto(await inviteLink(request, email))
  await expect(page.getByLabel('Email', { exact: true })).toHaveValue(email)
  await expectAccessible(page)
  await page.getByLabel('Full name').fill('Ada Lovelace')
  await page.getByLabel('Password', { exact: true }).fill(USER_PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()

  await expect(page.getByRole('heading', { name: 'Welcome, Ada' })).toBeVisible()
  await expect(page.getByText('Nothing applied for yet')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Notifications' })).toBeVisible()
  await expectAccessible(page)

  await openFromNavigation(page, 'Automation')
  await expect(page.getByRole('heading', { name: 'Automation' })).toBeVisible()
  await expectAccessible(page)
  await page.getByLabel(/Prepare applications for me every day/).check()
  await page.getByLabel('Drafts per day').fill('2')
  await page.getByRole('button', { name: 'Save rules' }).click()
  await expect(page.getByText('Saved. Automation is on.')).toBeVisible()

  await page.getByRole('link', { name: 'Notifications' }).click()
  await expect(page.getByText('No notifications')).toBeVisible()
  await expectAccessible(page)

  for (const name of ['Matches', 'Applications', 'Jobs']) {
    await openFromNavigation(page, name)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expectAccessible(page)
  }

  await openFromNavigation(page, 'Account settings')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download my data' }).click()
  expect((await download).suggestedFilename()).toMatch(/^jobpilot-data-.*\.zip$/)

  await page.getByRole('button', { name: 'Delete account' }).click()
  const dialog = page.getByRole('dialog', { name: 'Delete your account?' })
  await expectAccessible(page)
  await dialog.getByLabel('Your password', { exact: true }).fill(USER_PASSWORD)
  await dialog.getByRole('button', { name: 'Delete everything' }).click()
  await expect(page.getByText('Your account and all of its data have been deleted.')).toBeVisible()
  await expectAccessible(page)

  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill(email)
  await page.getByLabel('Password', { exact: true }).fill(USER_PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toBeVisible() // the account no longer exists
})

test('the admin sees system status', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill(ADMIN_EMAIL)
  await page.getByLabel('Password', { exact: true }).fill(ADMIN_PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: /^Welcome, / })).toBeVisible()
  await openFromNavigation(page, 'System status')
  await expect(page.getByRole('heading', { name: 'System status' })).toBeVisible()
  await expect(page.getByText('Recent runs')).toBeVisible()
  await expectAccessible(page)
})
