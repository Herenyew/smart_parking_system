import { api } from '@/api/client';
import type { ProfileUpdatePayload, User } from '@/models/user.model';

export function fetchProfile(signal?: AbortSignal) {
  return api<{ user: User }>('/profile', { signal });
}

export function updateProfile(payload: ProfileUpdatePayload) {
  return api<{ user: User }>('/profile', {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}
