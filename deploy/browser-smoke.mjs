// Optional local-only check of the built UI behind Caddy, not a public deployment.
import { chromium, expect } from '@playwright/test';

const origin = 'https://parking.example.com:18443';
const browser = await chromium.launch({
  headless: true,
  args: [
    '--host-resolver-rules=MAP parking.example.com 127.0.0.1',
    '--proxy-server=direct://',
    '--proxy-bypass-list=*',
  ],
});

try {
  // The parent smoke runner creates an ephemeral internal CA, never a real cert.
  // This exception is confined to the synthetic local test browser context.
  const context = await browser.newContext({ ignoreHTTPSErrors: true });
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);
  const pageErrors = [];
  const policyErrors = [];
  const externalRequests = [];
  page.on('pageerror', (error) => pageErrors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error' && /content security policy|refused to (load|execute|connect|frame|apply)/i.test(message.text())) {
      policyErrors.push(message.text());
    }
  });
  await context.route('**/*', async (route) => {
    if (new URL(route.request().url()).origin !== origin) {
      externalRequests.push(route.request().url());
      await route.abort();
      return;
    }
    await route.continue();
  });

  await page.goto(origin + '/login');
  await expect(page.getByRole('heading', { name: 'Welcome Back' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Register', exact: true })).toHaveCount(0);
  await expect(page.getByText(/Public registration is closed/)).toBeVisible();
  await page.getByLabel('Email', { exact: true }).fill('synthetic-smoke-no-mail@uaeu.ac.ae');
  await page.getByLabel('Password', { exact: true }).fill('Synthetic-only-password-123!');
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
  await expect(page).toHaveURL(origin + '/parking-map');
  await expect(page.getByRole('heading', { name: 'Parking Map', exact: true })).toBeVisible();
  await expect(page.getByText(/Operator-managed inventory\./).first()).toBeVisible();
  await expect(page.locator('header')).toHaveCSS('background-color', 'rgb(42, 45, 57)');
  await expect(page.locator('iframe')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Load Google map', exact: true })).toBeVisible();
  const cookie = (await context.cookies()).find((item) => item.name === 'parking_session');
  expect(cookie?.secure).toBe(true);
  expect(cookie?.httpOnly).toBe(true);
  console.log('PASS: production built UI login, capabilities, CSS/CSP, secure cookie and map consent');

  await page.reload();
  await expect(page.getByRole('heading', { name: 'Parking Map', exact: true })).toBeVisible();
  await page.goto(origin + '/profile');
  await expect(page.getByRole('heading', { name: 'Synthetic Smoke Account', exact: true })).toBeVisible();
  await page.goto(origin + '/parking-map');
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reserve Parking', exact: true })).toBeVisible();
  const date = new Date();
  date.setDate(date.getDate() + 2);
  const localDate = [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-');
  await page.getByLabel('Date', { exact: true }).fill(localDate);
  await page.getByLabel('Time', { exact: true }).fill('10:00');
  await page.getByRole('button', { name: 'TEST-1, standard, available', exact: true }).click();
  const response = page.waitForResponse((result) => result.url().endsWith('/api/reservations') && result.request().method() === 'POST');
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  const booking = await response;
  expect(booking.status()).toBe(201);
  expect(booking.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/);
  expect((await booking.json()).reservation.total).toBe(0);
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'View Sessions', exact: true }).click();
  await page.getByRole('button', { name: 'upcoming', exact: true }).click();
  const card = page.getByRole('article').filter({ hasText: 'Reserved: 2 hours' });
  await expect(card).toHaveCount(1);
  await card.getByRole('button', { name: 'Extend 1 hour', exact: true }).click();
  await page.getByRole('button', { name: 'Extend by 1 hour', exact: true }).click();
  await expect(page.getByText('Reservation extended by one hour. No payment was collected.', { exact: true })).toBeVisible();
  const extended = page.getByRole('article').filter({ hasText: 'Reserved: 3 hours' });
  await expect(extended).toHaveCount(1);
  await extended.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.getByRole('button', { name: 'Cancel reservation', exact: true }).click();
  await expect(page.getByText('Reservation cancelled.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'past', exact: true }).click();
  await expect(page.getByRole('article')).toContainText('cancelled');
  console.log('PASS: production built UI refresh, profile, free booking, extension and cancellation over HTTPS');

  await page.goto(origin + '/profile');
  await page.getByRole('button', { name: 'Logout', exact: true }).click();
  await expect(page).toHaveURL(origin + '/login');
  await page.goto(origin + '/sessions');
  await expect(page).toHaveURL(origin + '/login');
  expect(pageErrors).toEqual([]);
  expect(policyErrors).toEqual([]);
  expect(externalRequests).toEqual([]);
  console.log('PASS: production built UI logout/protected route; no page/CSP errors or external requests');
  await context.close();
} finally {
  await browser.close();
}
