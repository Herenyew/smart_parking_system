export interface User {
  id: string;
  fullName: string;
  studentId: string;
  email: string;
  phone: string;
  vehiclePlate: string;
  userType: string;
  gender: string;
}

export interface ParkingLot {
  id: number;
  name: string;
  available: number;
  total: number;
  distance: string;
  lat: number;
  lng: number;
  category: string;
  zoneType: string;
  hourlyRate: number;
}

export interface Reservation {
  id: string;
  lotId: number;
  lotName: string;
  spotId: string;
  startTime: string;
  endTime: string;
  duration: number;
  vehicleType: string;
  total: number;
  status: string;
  paymentStatus: string;
}

export const AUTH_EXPIRED_EVENT = 'parking:auth-expired';
export class ApiError extends Error {
  constructor(message: string, public readonly status: number, public readonly code?: string) {
    super(message);
    this.name = 'ApiError';
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  // Keep credentials and sensitive payloads on this origin and inside the API namespace.
  if (!/^\/(?!\/)/.test(path) || /[\\#\s]/.test(path)) {
    throw new ApiError('Only relative API paths are allowed.', 0, 'INVALID_PATH');
  }
  const url = new URL(`/api${path}`, window.location.origin);
  if (url.origin !== window.location.origin || !url.pathname.startsWith('/api/')) {
    throw new ApiError('Only relative API paths are allowed.', 0, 'INVALID_PATH');
  }
  const controller = new AbortController();
  const abort = () => controller.abort(options.signal?.reason);
  if (options.signal?.aborted) abort();
  else options.signal?.addEventListener('abort', abort, { once: true });
  let timedOut = false;
  const timer = window.setTimeout(() => { timedOut = true; controller.abort(); }, 15_000);
  try {
    const headers = new Headers(options.headers);
    if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
      credentials: 'same-origin',
      redirect: 'error',
      body: options.body ?? (['POST', 'PATCH'].includes(options.method?.toUpperCase() ?? '') ? '{}' : undefined),
      headers,
    });
    const publicEndpoint = ['/auth/login', '/auth/register', '/auth/logout', '/config', '/health', '/ready'].includes(url.pathname.slice(4));
    if (response.status === 401 && !publicEndpoint) {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
    let data: unknown;
    try { data = await response.json(); }
    catch (error) {
      if (controller.signal.aborted) throw error;
      if (response.ok) throw new ApiError('The server returned an invalid response. Please try again.', response.status, 'INVALID_RESPONSE');
    }
    if (!response.ok) {
      const body = data as { error?: unknown; code?: unknown } | undefined;
      throw new ApiError(
        typeof body?.error === 'string' ? body.error : `Request failed (${response.status}). Please try again.`,
        response.status,
        typeof body?.code === 'string' ? body.code : undefined,
      );
    }
    if (data == null) throw new ApiError('The server returned an empty response. Please try again.', response.status, 'INVALID_RESPONSE');
    return data as T;
  } catch (error) {
    if (options.signal?.aborted) throw new DOMException('The request was cancelled.', 'AbortError');
    if (timedOut) throw new ApiError('The server took too long to respond. Please try again.', 0, 'TIMEOUT');
    if (error instanceof ApiError || (error instanceof Error && error.name === 'AbortError')) throw error;
    throw new ApiError('Unable to reach the server. Check your connection and try again.', 0, 'NETWORK_ERROR');
  } finally {
    window.clearTimeout(timer);
    options.signal?.removeEventListener('abort', abort);
  }
}
