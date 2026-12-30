import { api } from '@/api/client';
import type {
  CreateReservationPayload,
  Reservation,
} from '@/models/reservation.model';

export function fetchReservations(signal?: AbortSignal) {
  return api<{ reservations: Reservation[] }>('/reservations', { signal });
}

export function createReservation(
  payload: CreateReservationPayload,
  idempotencyKey: string,
) {
  return api<{ reservation: Reservation }>('/reservations', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(payload),
  });
}

export function cancelReservation(bookingId: string) {
  return api<{ reservation: Reservation }>(`/reservations/${bookingId}/cancel`, {
    method: 'POST',
  });
}

export function endReservation(bookingId: string) {
  return api<{ reservation: Reservation }>(`/reservations/${bookingId}/end`, {
    method: 'POST',
  });
}

export function extendReservation(bookingId: string, idempotencyKey: string) {
  return api<{ reservation: Reservation }>(`/reservations/${bookingId}/extend`, {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({ hours: 1 }),
  });
}
