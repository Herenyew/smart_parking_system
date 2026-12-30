import { api } from '@/api/client';
import type { ParkingLot, ParkingSpot } from '@/models/parking.model';

export function fetchLots(signal?: AbortSignal) {
  return api<{ lots: ParkingLot[] }>('/lots', { signal });
}

export function fetchLotSpots(
  lotId: number,
  startIso: string,
  duration: number,
  signal?: AbortSignal,
) {
  const params = new URLSearchParams({
    start: startIso,
    duration: String(duration),
  });
  return api<{ spots: ParkingSpot[] }>(`/lots/${lotId}/spots?${params.toString()}`, {
    signal,
  });
}
