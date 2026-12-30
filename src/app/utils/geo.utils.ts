export interface Coordinates {
  lat: number;
  lng: number;
}

const EARTH_RADIUS_METERS = 6_371_000;
const WALK_METERS_PER_MIN = 80; // ~4.8 km/h
const DRIVE_METERS_PER_MIN = 580; // ~35 km/h urban average

export function haversineDistanceMeters(a: Coordinates, b: Coordinates): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const sinLat = Math.sin(dLat / 2);
  const sinLng = Math.sin(dLng / 2);
  const h = sinLat * sinLat + Math.cos(lat1) * Math.cos(lat2) * sinLng * sinLng;
  return 2 * EARTH_RADIUS_METERS * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
}

export function formatDistance(meters: number): string {
  if (meters < 1000) return `${Math.max(10, Math.round(meters / 10) * 10)} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}

export function estimateTravelTimes(meters: number): {
  driveMinutes: number;
  walkMinutes: number;
} {
  return {
    driveMinutes: Math.max(1, Math.round(meters / DRIVE_METERS_PER_MIN)),
    walkMinutes: Math.max(1, Math.round(meters / WALK_METERS_PER_MIN)),
  };
}

export function buildGoogleMapsEmbedUrl(
  destination: Coordinates,
  origin?: Coordinates | null,
): string {
  if (origin) {
    const saddr = encodeURIComponent(`${origin.lat},${origin.lng}`);
    const daddr = encodeURIComponent(`${destination.lat},${destination.lng}`);
    return `https://www.google.com/maps?saddr=${saddr}&daddr=${daddr}&output=embed`;
  }
  const query = encodeURIComponent(`${destination.lat},${destination.lng}`);
  return `https://www.google.com/maps?q=${query}&z=16&output=embed`;
}

export function buildGoogleMapsNavigationUrl(
  destination: Coordinates,
  origin?: Coordinates | null,
): string {
  const params = new URLSearchParams({
    api: '1',
    destination: `${destination.lat},${destination.lng}`,
    travelmode: 'driving',
  });
  if (origin) {
    params.set('origin', `${origin.lat},${origin.lng}`);
  }
  return `https://www.google.com/maps/dir/?${params.toString()}`;
}
