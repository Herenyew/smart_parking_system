export const API_TIMEOUT_MS = 15_000;

export const AUTH_EXPIRED_EVENT = 'parking:auth-expired';

export const PUBLIC_API_ENDPOINTS = [
  '/auth/login',
  '/auth/register',
  '/auth/logout',
  '/config',
  '/health',
  '/ready',
] as const;
