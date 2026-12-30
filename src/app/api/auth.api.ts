import { api } from '@/api/client';
import type { LoginPayload, RegisterPayload, User } from '@/models/user.model';

export function fetchCurrentUser(signal?: AbortSignal) {
  return api<{ user: User }>('/auth/me', { signal });
}

export function loginUser(payload: LoginPayload) {
  return api<{ user: User }>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function registerUser(payload: RegisterPayload) {
  return api<{ user: User }>('/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function logoutUser() {
  return api<{ ok: boolean }>('/auth/logout', { method: 'POST' });
}
