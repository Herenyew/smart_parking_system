import { api } from '@/api/client';
import type { NotificationItem } from '@/models/notification.model';

export function fetchNotifications(signal?: AbortSignal) {
  return api<{ notifications: NotificationItem[] }>('/notifications', { signal });
}
