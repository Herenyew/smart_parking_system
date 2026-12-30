import { test, expect, type APIRequestContext, type Page } from '@playwright/test';
import type { Reservation } from '../src/app/api';
import { randomUUID } from 'node:crypto';

const password = 'Parking-e2e-password-2026!';
async function fillRegistration(page: Page) {
  const email = `e2e-${randomUUID()}@uaeu.ac.ae`;
  await page.getByLabel('Full Name', { exact: true }).fill('Browser Test');
  await page.getByLabel('Student ID', { exact: true }).fill(`T${Date.now()}`);
  await page.getByLabel('University Email').fill(email);
  await page.getByLabel('Phone Number', { exact: true }).fill('+971501234567');
  await page.getByLabel('Vehicle Plate Number').fill('TEST 1234');
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByLabel('Confirm Password', { exact: true }).fill(password);
  return email;
}
async function register(page: Page) {
  await page.goto('/register');
  const email = await fillRegistration(page);
  await page.getByRole('button', { name: 'Create Account', exact: true }).click();
  await expect(page).toHaveURL(/\/parking-map$/);
  await expect(page.getByRole('button', { name: 'Refresh availability' })).toBeEnabled();
  return email;
}
async function openBooking(page: Page, category: 'Free' | 'Paid') {
  await page.goto('/parking-map');
  await page.getByRole('button', { name: category, exact: true }).click();
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reserve Parking', exact: true })).toBeVisible();
  const date = new Date();
  date.setDate(date.getDate() + 2);
  const local = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  await page.getByLabel('Date', { exact: true }).fill(local);
  await page.getByLabel('Time', { exact: true }).fill('10:00');
  await page.getByRole('button', { name: /, standard, available$/ }).first().click();
}

type BookingDetails = Pick<Reservation, 'lotId' | 'spotId' | 'startTime' | 'duration' | 'vehicleType'>;

async function selectedBooking(page: Page): Promise<BookingDetails> {
  const date = await page.getByLabel('Date', { exact: true }).inputValue();
  const time = await page.getByLabel('Time', { exact: true }).inputValue();
  const selected = page.getByRole('button', { name: /, standard, available$/ }).and(page.locator('[aria-pressed="true"]'));
  const label = await selected.getAttribute('aria-label');
  return {
    lotId: Number(new URL(page.url()).searchParams.get('lotId')),
    spotId: label!.split(',')[0],
    startTime: await page.evaluate(({ date, time }) => new Date(`${date}T${time}`).toISOString(), { date, time }),
    duration: 2,
    vehicleType: 'sedan',
  };
}

async function registerCompetingUser(request: APIRequestContext) {
  const response = await request.post('/api/auth/register', {
    data: {
      fullName: 'Competing Browser Test', studentId: `T${randomUUID()}`,
      email: `e2e-${randomUUID()}@uaeu.ac.ae`, phone: '+971501234567',
      password, vehiclePlate: 'TEST 5678', userType: 'student', gender: 'male',
    }
  });
  expect(response.status()).toBe(201);
}

async function reserveWithApi(request: APIRequestContext, body: BookingDetails): Promise<Reservation> {
  const response = await request.post('/api/reservations', { data: body, headers: { 'Idempotency-Key': randomUUID() } });
  expect(response.status()).toBe(201);
  return (await response.json()).reservation;
}

test.beforeEach(async ({ page }) => {
  // The embedded reference map is unrelated to booking and must not make E2E depend on Google.
  await page.route('https://www.google.com/**', (route) => route.abort());
});

test('register, refresh session, profile save, logout, invalid login and login retry', async ({ page }) => {
  const email = await register(page);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Sharjah Parking Map' })).toBeVisible();
  await page.goto('/profile');
  await page.getByRole('button', { name: 'Edit profile', exact: true }).click();
  await page.getByLabel('Full name', { exact: true }).fill('Updated Browser Name');
  await page.getByRole('button', { name: 'Save Profile', exact: true }).click();
  await expect(page.getByRole('status')).toHaveText('Profile saved.');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Updated Browser Name' })).toBeVisible();
  await page.getByRole('button', { name: 'Logout', exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill('incorrect-password');
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText(/invalid|incorrect/i);
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
  await expect(page).toHaveURL(/\/parking-map$/);
});

for (const category of ['Free', 'Paid'] as const) {
  test(`${category} reservation, extension and cancellation use real Flask`, async ({ page }) => {
    await register(page);
    await openBooking(page, category);
    const response = page.waitForResponse((r) => r.url().endsWith('/api/reservations') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
    const created = await response;
    expect(created.status()).toBe(201);
    expect(created.request().headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/);
    const { reservation } = await created.json();
    expect(reservation.total).toBe(category === 'Free' ? 0 : 7);
    await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
    await page.getByRole('button', { name: 'View Sessions', exact: true }).click();
    await page.getByRole('button', { name: 'upcoming', exact: true }).click();
    await page.getByRole('button', { name: 'Extend 1 hour', exact: true }).click();
    await page.getByRole('button', { name: 'Extend by 1 hour', exact: true }).click();
    await expect(page.getByText('Reservation extended by one hour. No payment was collected.', { exact: true })).toBeVisible();
    await expect(page.getByRole('article')).toContainText('Reserved: 3 hours');
    await expect(page.getByRole('article')).toContainText(category === 'Free' ? 'AED 0.00' : 'AED 10.00');
    await page.getByRole('button', { name: 'Cancel', exact: true }).click();
    await page.getByRole('button', { name: 'Cancel reservation', exact: true }).click();
    await expect(page.getByText('Reservation cancelled.', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'past', exact: true }).click();
    await expect(page.getByRole('article')).toContainText('cancelled');
  });
}

test('503 during boot stays on retry splash, not login; retry succeeds', async ({ page }) => {
  await page.route('**/api/auth/me', (route) => route.fulfill({ status: 503, json: { error: 'Database temporarily unavailable' } }));
  await page.goto('/sessions');
  await expect(page.getByRole('heading', { name: 'Unable to connect' })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveText('Database temporarily unavailable');
  await expect(page).toHaveURL(/\/sessions$/);
  await page.unroute('**/api/auth/me');
  await page.getByRole('button', { name: 'Retry connection' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome Back' })).toBeVisible();
});

test('anonymous protected route redirects without an expired-session notice', async ({ page }) => {
  await page.goto('/profile');
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText(/Your session has expired/)).toHaveCount(0);
  await expect(page.getByLabel('Email', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Password', { exact: true })).toBeVisible();
});

test('protected 401 clears session through guard and explains sign-in', async ({ page }) => {
  await register(page);
  await page.route('**/api/lots', (route) => route.fulfill({ status: 401, json: { error: 'Authentication required' } }));
  await page.getByRole('button', { name: 'Refresh availability' }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('status')).toContainText('Your session has expired');
});

test('403 registration still explains operator provisioning if config allowed registration', async ({ page }) => {
  await page.route('**/api/auth/register', (route) => route.fulfill({ status: 403, json: { error: 'Registration disabled' } }));
  await page.goto('/register');
  await fillRegistration(page);
  await page.getByRole('button', { name: 'Create Account', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Please email your parking operator');
});

test('blocked browser storage does not break onboarding or auth', async ({ page }) => {
  await page.addInitScript(() => {
    for (const name of ['localStorage', 'sessionStorage']) {
      Object.defineProperty(window, name, { configurable: true, get() { throw new DOMException('Blocked', 'SecurityError'); } });
    }
  });
  await register(page);
  await openBooking(page, 'Free');
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
});

test('uncertain booking is not retried automatically; same intent key survives refresh', async ({ page }) => {
  await register(page);
  await openBooking(page, 'Paid');
  const url = page.url();
  const spot = await page.getByRole('button', { name: /, standard, available$/ }).first().getAttribute('aria-label');
  const date = await page.getByLabel('Date', { exact: true }).inputValue();
  const keys: string[] = [];
  await page.route('**/api/reservations', async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    keys.push(route.request().headers()['idempotency-key']);
    await route.abort('connectionfailed');
  });
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Your booking may have been saved');
  expect(keys).toHaveLength(1);
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect.poll(() => keys.length).toBe(2);
  expect(keys[1]).toBe(keys[0]);
  await page.goto(url);
  await page.getByLabel('Date', { exact: true }).fill(date);
  await page.getByLabel('Time', { exact: true }).fill('10:00');
  await page.getByRole('button', { name: spot!, exact: true }).click();
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect.poll(() => keys.length).toBe(3);
  expect(keys[2]).toBe(keys[0]);
  await page.getByRole('button', { name: 'SUV', exact: true }).click();
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect.poll(() => keys.length).toBe(4);
  expect(keys[3]).not.toBe(keys[0]);
});

test('lost response after commit replays the same booking without a duplicate', async ({ page }) => {
  await register(page);
  await openBooking(page, 'Paid');
  const keys: string[] = [];
  await page.route('**/api/reservations', async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    keys.push(route.request().headers()['idempotency-key']);
    if (keys.length > 1) return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    await route.abort('connectionfailed');
  });
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Your booking may have been saved');
  expect(keys).toHaveLength(1);
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
  expect(keys).toHaveLength(2);
  expect(keys[1]).toBe(keys[0]);
  const response = await page.request.get('/api/reservations');
  const { reservations } = await response.json();
  expect(reservations).toHaveLength(1);
  expect(reservations[0].total).toBe(7);
});

test('reservation conflict retires its cached 409 key so the released interval can be booked', async ({ page, request }) => {
  await register(page);
  await openBooking(page, 'Free');
  const body = await selectedBooking(page);
  await registerCompetingUser(request);
  const competing = await reserveWithApi(request, body);
  const attempts: { key: string; body: BookingDetails }[] = [];
  page.on('request', (attempt) => {
    if (attempt.url().endsWith('/api/reservations') && attempt.method() === 'POST') {
      attempts.push({ key: attempt.headers()['idempotency-key'], body: attempt.postDataJSON() });
    }
  });
  const conflict = page.waitForResponse((response) => response.url().endsWith('/api/reservations') && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  expect((await conflict).status()).toBe(409);
  await expect(page.getByRole('alert')).toContainText(/already reserved/i);
  expect((await request.post(`/api/reservations/${competing.id}/cancel`, { data: {} })).status()).toBe(200);
  await page.getByRole('button', { name: 'Refresh spots', exact: true }).click();
  await page.getByRole('button', { name: `${body.spotId}, standard, available`, exact: true }).click();
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
  expect(attempts).toHaveLength(2);
  expect(attempts[1].body).toEqual(attempts[0].body);
  expect(attempts[1].key).not.toBe(attempts[0].key);
});

test('successful booking can be cancelled and rebooked with exactly the same details and a new key', async ({ page }) => {
  await register(page);
  await openBooking(page, 'Free');
  const body = await selectedBooking(page);
  const date = await page.getByLabel('Date', { exact: true }).inputValue();
  const time = await page.getByLabel('Time', { exact: true }).inputValue();
  const created = page.waitForResponse((response) => response.url().endsWith('/api/reservations') && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  const originalResponse = await created;
  const original: Reservation = (await originalResponse.json()).reservation;
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
  await page.getByRole('button', { name: 'View Sessions', exact: true }).click();
  await page.getByRole('button', { name: 'upcoming', exact: true }).click();
  await page.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.getByRole('button', { name: 'Cancel reservation', exact: true }).click();
  await expect(page.getByText('Reservation cancelled.', { exact: true })).toBeVisible();
  await page.goto(`/reserve?lotId=${body.lotId}`);
  await page.getByLabel('Date', { exact: true }).fill(date);
  await page.getByLabel('Time', { exact: true }).fill(time);
  await page.getByRole('button', { name: `${body.spotId}, standard, available`, exact: true }).click();
  const rebooked = page.waitForResponse((response) => response.url().endsWith('/api/reservations') && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  const newResponse = await rebooked;
  expect(newResponse.status()).toBe(201);
  expect(newResponse.request().postDataJSON()).toEqual(originalResponse.request().postDataJSON());
  expect(newResponse.request().headers()['idempotency-key']).not.toBe(originalResponse.request().headers()['idempotency-key']);
  const replacement: Reservation = (await newResponse.json()).reservation;
  expect(replacement.id).not.toBe(original.id);
  expect(replacement.status).toBe('upcoming');
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
  const reservations: Reservation[] = (await (await page.request.get('/api/reservations')).json()).reservations;
  expect(reservations).toHaveLength(2);
  expect(reservations.find((item) => item.id === original.id)?.status).toBe('cancelled');
});

test('extension conflict retires its cached 409 key so the released hour can be extended', async ({ page, request }) => {
  await register(page);
  await openBooking(page, 'Free');
  const body = await selectedBooking(page);
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
  await registerCompetingUser(request);
  const competing = await reserveWithApi(request, { ...body, startTime: new Date(Date.parse(body.startTime) + 2 * 3_600_000).toISOString(), duration: 1 });
  await page.getByRole('button', { name: 'View Sessions', exact: true }).click();
  await page.getByRole('button', { name: 'upcoming', exact: true }).click();
  const attempts: { key: string; body: unknown }[] = [];
  page.on('request', (attempt) => {
    if (attempt.url().endsWith('/extend') && attempt.method() === 'POST') {
      attempts.push({ key: attempt.headers()['idempotency-key'], body: attempt.postDataJSON() });
    }
  });
  await page.getByRole('button', { name: 'Extend 1 hour', exact: true }).click();
  const conflict = page.waitForResponse((response) => response.url().endsWith('/extend'));
  await page.getByRole('button', { name: 'Extend by 1 hour', exact: true }).click();
  expect((await conflict).status()).toBe(409);
  await expect(page.getByRole('alert')).toBeVisible();
  expect((await request.post(`/api/reservations/${competing.id}/cancel`, { data: {} })).status()).toBe(200);
  await page.getByRole('button', { name: 'Extend 1 hour', exact: true }).click();
  await page.getByRole('button', { name: 'Extend by 1 hour', exact: true }).click();
  await expect(page.getByText('Reservation extended by one hour. No payment was collected.', { exact: true })).toBeVisible();
  await expect(page.getByRole('article')).toContainText('Reserved: 3 hours');
  expect(attempts).toHaveLength(2);
  expect(attempts[1].body).toEqual(attempts[0].body);
  expect(attempts[1].key).not.toBe(attempts[0].key);
  expect(await page.evaluate(() => Object.keys(sessionStorage).filter((key) => key.startsWith('parking:intent:')))).toEqual([]);
});

test('root error boundary provides an accessible reload fallback', async ({ page }) => {
  await register(page);
  await page.route('**/api/lots', (route) => route.fulfill({ json: { lots: null } }));
  await page.getByRole('button', { name: 'Refresh availability' }).click();
  await expect(page.getByRole('heading', { name: 'Something went wrong' })).toBeVisible();
  await expect(page.getByRole('alert')).toContainText('Please reload');
  await page.unroute('**/api/lots');
  await page.getByRole('button', { name: 'Reload and retry' }).click();
  await expect(page.getByRole('heading', { name: 'Sharjah Parking Map' })).toBeVisible();
});

const productionConfig = {
  environment: 'production',
  inventoryMode: 'operator',
  registrationEnabled: false,
  paymentsEnabled: false,
};
const operatorNotice = 'Operator-managed inventory. Availability reflects app reservations, not physical sensors.';

for (const scenario of ['unavailable', 'unauthorized', 'invalid'] as const) {
  test(`config ${scenario} fails closed at boot and retries without treating it as anonymous auth`, async ({ page }) => {
    await page.route('**/api/config', (route) => route.fulfill(scenario === 'invalid'
      ? { json: { ...productionConfig, registrationEnabled: 'false' } }
      : { status: scenario === 'unauthorized' ? 401 : 503, json: { error: 'Configuration unavailable' } }));
    await page.goto('/register');
    await expect(page.getByRole('heading', { name: 'Unable to connect' })).toBeVisible();
    await expect(page).toHaveURL(/\/register$/);
    await expect(page.getByLabel('University Email')).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Welcome Back' })).toHaveCount(0);
    await page.unroute('**/api/config');
    await page.getByRole('button', { name: 'Retry connection' }).click();
    await expect(page.getByLabel('University Email')).toBeVisible();
    await expect(page.getByText(/Your session has expired/)).toHaveCount(0);
  });
}

test('production closed registration blocks direct form access and exposes unavailable sign-in features', async ({ page }) => {
  let registrationRequests = 0;
  page.on('request', (request) => {
    if (request.url().endsWith('/api/auth/register')) registrationRequests += 1;
  });
  await page.route('**/api/config', (route) => route.fulfill({ json: productionConfig }));
  await page.goto('/register');
  await expect(page.getByRole('heading', { name: 'Operator-managed accounts' })).toBeVisible();
  await expect(page.getByText(/Please email your parking operator/)).toBeVisible();
  await expect(page.getByLabel('University Email')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Create Account', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Back to sign in' }).click();
  await expect(page.getByRole('button', { name: 'Register', exact: true })).toHaveCount(0);
  await expect(page.getByText(/Accounts are managed by your parking operator/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign in with Google (unavailable)', exact: true })).toBeDisabled();
  await page.getByRole('button', { name: 'Forgot Password?' }).click();
  await expect(page.getByRole('alert')).toContainText('Please contact your parking operator');
  expect(registrationRequests).toBe(0);
});

test('production operator inventory has truthful labels across booking, sessions, welcome and settings', async ({ page }) => {
  await register(page);
  await page.route('**/api/config', (route) => route.fulfill({ json: productionConfig }));
  await page.goto('/parking-map');
  await expect(page.getByRole('heading', { name: 'Parking Map', exact: true })).toBeVisible();
  await expect(page.getByText(operatorNotice, { exact: false })).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/simulated|seeded/i);
  await openBooking(page, 'Free');
  await expect(page.getByText(operatorNotice, { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Reservation Confirmed!' })).toBeVisible();
  await expect(page.getByText(operatorNotice, { exact: false })).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/simulated|seeded/i);
  await page.getByRole('button', { name: 'View Sessions', exact: true }).click();
  await expect(page.getByText(operatorNotice, { exact: false })).toBeVisible();
  await page.goto('/settings');
  await expect(page.getByText(operatorNotice, { exact: true })).toBeVisible();
  await expect(page.getByText(/Accounts are managed by your parking operator/)).toBeVisible();
  await page.goto('/welcome');
  await expect(page.getByRole('heading', { name: 'Welcome to Smart Parking', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByText(operatorNotice, { exact: true })).toBeVisible();
});

test('unconfigured inventory is not described as simulated or operator managed', async ({ page }) => {
  await register(page);
  await page.route('**/api/config', (route) => route.fulfill({ json: { ...productionConfig, inventoryMode: 'unconfigured' } }));
  await page.goto('/parking-map');
  await expect(page.getByRole('heading', { name: 'Parking Map', exact: true })).toBeVisible();
  await expect(page.getByText(/Parking inventory is not configured/)).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/simulated|operator-managed inventory/i);
});

test('Google map sends no request and creates no iframe before explicit consent', async ({ page }) => {
  let googleRequests = 0;
  await page.route('https://www.google.com/**', (route) => {
    googleRequests += 1;
    return route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>Test map</title>' });
  });
  await register(page);
  await expect(page.locator('iframe')).toHaveCount(0);
  await expect(page.getByText(/sharing your IP address, browser information/)).toBeVisible();
  expect(googleRequests).toBe(0);
  await page.getByRole('button', { name: 'Load Google map', exact: true }).click();
  await expect(page.locator('iframe')).toHaveCount(1);
  await expect(page.locator('iframe')).toHaveAttribute('referrerpolicy', 'no-referrer');
  await expect.poll(() => googleRequests).toBe(1);
  await page.getByRole('button', { name: 'Hide Google map', exact: true }).click();
  await expect(page.locator('iframe')).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Load Google map', exact: true })).toBeEnabled();
  await expect(page.locator('iframe')).toHaveCount(0);
  expect(googleRequests).toBe(1);
});

test('navigating away does not abort a committed booking or create a duplicate', async ({ page }) => {
  await register(page);
  await openBooking(page, 'Free');
  let committed = false;
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/api/reservations', async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    committed = true;
    await gate;
    await route.fulfill({ response });
  });
  await page.getByRole('button', { name: 'Reserve Spot', exact: true }).click();
  await expect.poll(() => committed).toBe(true);
  await page.getByRole('button', { name: 'Check Parking Sessions' }).click();
  release();
  await page.getByRole('button', { name: 'upcoming', exact: true }).click();
  await expect(page.getByRole('article')).toHaveCount(1);
  await expect(page).toHaveURL(/\/sessions$/);
});
