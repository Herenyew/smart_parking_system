import { useCallback, useEffect, useRef, useState } from 'react';
import type { Coordinates } from '@/utils/geo.utils';

export interface LivePosition extends Coordinates {
  accuracy: number;
  updatedAt: number;
}

export function useGeolocation() {
  const [position, setPosition] = useState<LivePosition | null>(null);
  const [tracking, setTracking] = useState(false);
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState('');
  const watchIdRef = useRef<number | null>(null);

  const stopTracking = useCallback(() => {
    if (watchIdRef.current !== null && 'geolocation' in navigator) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    setTracking(false);
    setLocating(false);
  }, []);

  const startTracking = useCallback(() => {
    if (!('geolocation' in navigator)) {
      setError('Live GPS tracking is not supported by this browser.');
      return;
    }
    stopTracking();
    setError('');
    setLocating(true);
    setTracking(true);

    watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        setPosition({
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          accuracy: Math.round(pos.coords.accuracy),
          updatedAt: pos.timestamp,
        });
        setLocating(false);
        setError('');
      },
      (geoErr) => {
        setLocating(false);
        if (geoErr.code === geoErr.PERMISSION_DENIED) {
          setError('Location permission denied. Enable GPS access in your browser settings.');
          stopTracking();
        } else if (geoErr.code === geoErr.POSITION_UNAVAILABLE) {
          setError('Unable to determine your current GPS position.');
        } else if (geoErr.code === geoErr.TIMEOUT) {
          setError('GPS signal timed out. Retrying…');
        } else {
          setError('Unable to track live location.');
        }
      },
      {
        enableHighAccuracy: true,
        maximumAge: 5_000,
        timeout: 15_000,
      },
    );
  }, [stopTracking]);

  useEffect(() => stopTracking, [stopTracking]);

  return {
    position,
    tracking,
    locating,
    error,
    startTracking,
    stopTracking,
  };
}
