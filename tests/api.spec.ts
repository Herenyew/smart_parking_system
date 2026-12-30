import { test, expect } from '@playwright/test';
import type { ApiError as ApiFailure } from '../src/app/api';

test('shared API validates paths, preserves typed errors and aborts, and limits expiry events to protected 401', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Welcome Back' })).toBeVisible();
  const result = await page.evaluate(async () => {
    const source = '/src/app/api/client.ts';
    const { api, ApiError, AUTH_EXPIRED_EVENT } = await import(source);
    const original = window.fetch;
    let calls = 0;
    let expiry = 0;
    let status = 401;
    const listener = () => { expiry += 1; };
    window.addEventListener(AUTH_EXPIRED_EVENT, listener);
    window.fetch = async () => {
      calls += 1;
      return new Response(JSON.stringify({ error: 'Backend message', code: 'BACKEND_CODE' }), { status, headers: { 'Content-Type': 'application/json' } });
    };
    async function failure(path: string, options = {}) {
      try { await api(path, options); return null; }
      catch (error) {
        if (error instanceof ApiError) {
          const failure = error as ApiFailure;
          return { name: failure.name, status: failure.status, code: failure.code, message: failure.message };
        }
        return { name: (error as Error).name };
      }
    }
    try {
      const invalid = [];
      for (const path of ['https://example.com/api/profile', '//example.com/api/profile', '/\\example.com', '/../../outside', '/profile#fragment']) {
        invalid.push(await failure(path));
      }
      const invalidCalls = calls;
      const login = await failure('/auth/login', { method: 'POST' });
      await failure('/auth/register', { method: 'POST' });
      await failure('/config');
      const publicExpiry = expiry;
      const protectedError = await failure('/auth/me');
      const protectedExpiry = expiry;
      status = 503;
      await failure('/profile');
      const outageExpiry = expiry;
      let receivedSignal = false;
      window.fetch = async (_input, options) => {
        receivedSignal = options?.signal instanceof AbortSignal;
        return new Promise((_resolve, reject) => {
          options?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
          if (options?.signal?.aborted) reject(new DOMException('Aborted', 'AbortError'));
        });
      };
      const controller = new AbortController();
      const pending = failure('/profile', { signal: controller.signal });
      controller.abort();
      const aborted = await pending;
      return { invalid, invalidCalls, login, publicExpiry, protectedError, protectedExpiry, outageExpiry, receivedSignal, aborted };
    } finally {
      window.fetch = original;
      window.removeEventListener(AUTH_EXPIRED_EVENT, listener);
    }
  });
  expect(result.invalidCalls).toBe(0);
  expect(result.invalid.every((item) => item?.name === 'ApiError')).toBe(true);
  expect(result.login).toMatchObject({ status: 401, code: 'BACKEND_CODE', message: 'Backend message' });
  expect(result.publicExpiry).toBe(0);
  expect(result.protectedError).toMatchObject({ status: 401, code: 'BACKEND_CODE' });
  expect(result.protectedExpiry).toBe(1);
  expect(result.outageExpiry).toBe(1);
  expect(result.receivedSignal).toBe(true);
  expect(result.aborted).toEqual({ name: 'AbortError' });
});

test('shared API has a 15-second timeout and never automatically retries', async ({ page }) => {
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Welcome Back' })).toBeVisible();
  await page.clock.install({ time: new Date('2026-01-01T00:00:00Z') });
  await page.clock.pauseAt(new Date('2026-01-01T00:00:01Z'));
  await page.evaluate(async () => {
    const source = '/src/app/api/client.ts';
    const { api } = await import(source);
    const original = window.fetch;
    const state = window as unknown as { apiResult: unknown; apiCalls: number };
    state.apiResult = null;
    state.apiCalls = 0;
    window.fetch = async (_input, options) => {
      state.apiCalls += 1;
      return new Promise((_resolve, reject) => {
        options?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
      });
    };
    void api('/reservations', { method: 'POST' }).catch((error: { name: string; status: number; code: string }) => {
      state.apiResult = { name: error.name, status: error.status, code: error.code };
    }).finally(() => { window.fetch = original; });
  });
  await page.clock.fastForward(14_999);
  expect(await page.evaluate(() => (window as unknown as { apiResult: unknown }).apiResult)).toBeNull();
  await page.clock.fastForward(1);
  await expect.poll(() => page.evaluate(() => (window as unknown as { apiResult: unknown }).apiResult)).toEqual({ name: 'ApiError', status: 0, code: 'TIMEOUT' });
  expect(await page.evaluate(() => (window as unknown as { apiCalls: number }).apiCalls)).toBe(1);
});
