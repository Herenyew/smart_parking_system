import { useState } from 'react';
import { Crosshair, ExternalLink, MapPin, Navigation } from 'lucide-react';
import type { LivePosition } from '@/hooks/useGeolocation';
import type { ParkingLot } from '@/models/parking.model';
import {
  buildGoogleMapsEmbedUrl,
  buildGoogleMapsNavigationUrl,
  estimateTravelTimes,
  formatDistance,
  haversineDistanceMeters,
} from '@/utils/geo.utils';

interface ParkingGoogleMapProps {
  selectedLot: ParkingLot | undefined;
  position: LivePosition | null;
  tracking: boolean;
  locating: boolean;
  geoError: string;
  onStartTracking: () => void;
  onStopTracking: () => void;
}

export function ParkingGoogleMap({
  selectedLot,
  position,
  tracking,
  locating,
  geoError,
  onStartTracking,
  onStopTracking,
}: ParkingGoogleMapProps) {
  const [mapConsent, setMapConsent] = useState(false);
  const [showRoute, setShowRoute] = useState(true);

  const distanceMeters =
    position && selectedLot
      ? haversineDistanceMeters(position, { lat: selectedLot.lat, lng: selectedLot.lng })
      : null;
  const travel = distanceMeters !== null ? estimateTravelTimes(distanceMeters) : null;

  const embedUrl = selectedLot
    ? buildGoogleMapsEmbedUrl(
        { lat: selectedLot.lat, lng: selectedLot.lng },
        position && showRoute ? position : null,
      )
    : '';

  const navUrl = selectedLot
    ? buildGoogleMapsNavigationUrl(
        { lat: selectedLot.lat, lng: selectedLot.lng },
        position,
      )
    : '';

  return (
    <section aria-label="Optional Google map" className="h-80 sm:h-96 relative bg-[#2a2d39]">
      {mapConsent && selectedLot ? (
        <>
          <iframe
            title="Selected parking area Google map"
            src={embedUrl}
            width="100%"
            height="100%"
            style={{ border: 0 }}
            allowFullScreen
            referrerPolicy="no-referrer"
          />

          <div className="absolute top-3 right-3 flex flex-wrap items-center justify-end gap-2">
            {position && (
              <button
                type="button"
                onClick={() => setShowRoute((value) => !value)}
                className="bg-[#2a2d39]/95 text-white px-3 py-2 rounded-xl text-xs font-medium border border-gray-600 hover:bg-[#343846] transition"
              >
                {showRoute ? 'Show lot pin' : 'Show live route'}
              </button>
            )}
            <button
              type="button"
              onClick={tracking ? onStopTracking : onStartTracking}
              className={`px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 transition border ${
                tracking
                  ? 'bg-emerald-700/95 text-white border-emerald-500'
                  : 'bg-[#2a2d39]/95 text-white border-gray-600 hover:bg-[#343846]'
              }`}
            >
              <Crosshair className={`w-3.5 h-3.5 ${locating ? 'animate-spin' : ''}`} />
              {locating ? 'Locating…' : tracking ? 'Live GPS On' : 'Track My Location'}
            </button>
            <button
              type="button"
              onClick={() => setMapConsent(false)}
              className="bg-[#2a2d39]/95 text-white px-3 py-2 rounded-xl text-xs font-medium border border-gray-600 hover:bg-[#343846] transition"
            >
              Hide Google map
            </button>
          </div>

          <div className="absolute bottom-3 left-3 right-3 bg-black/80 backdrop-blur-sm rounded-xl px-3 py-2 text-gray-200 text-xs flex flex-wrap items-center justify-between gap-2">
            {position && distanceMeters !== null && travel ? (
              <span className="flex items-center gap-2">
                <span className="inline-block w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                Live GPS (±{position.accuracy}m) · {formatDistance(distanceMeters)} from{' '}
                <strong className="text-white">{selectedLot.name}</strong> · ~
                {travel.driveMinutes} min drive / {travel.walkMinutes} min walk
              </span>
            ) : geoError ? (
              <span role="alert" className="text-amber-300">
                {geoError}
              </span>
            ) : (
              <span>
                Google Map centered on <strong className="text-white">{selectedLot.name}</strong>.
                Tap <strong>Track My Location</strong> for live GPS distance &amp; route.
              </span>
            )}
            <a
              href={navUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="text-[#f09052] hover:underline font-semibold inline-flex items-center gap-1 shrink-0"
            >
              <Navigation className="w-3.5 h-3.5" />
              Navigate
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </>
      ) : (
        <div className="h-full flex flex-col items-center justify-center gap-4 p-6 text-center">
          <MapPin className="w-10 h-10 text-[#d97538]" aria-hidden="true" />
          <p id="map-privacy-notice" className="text-gray-300 max-w-lg text-sm">
            The map is optional. Loading it sends a request to Google, sharing your IP address,
            browser information, and the selected parking area&apos;s coordinates. You can browse
            lots and book without loading the map.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              disabled={!selectedLot}
              aria-describedby="map-privacy-notice"
              onClick={() => setMapConsent(true)}
              className="bg-[#7a3a4a] text-white px-6 py-3 rounded-xl disabled:opacity-50 hover:bg-[#8a4a5a] transition font-medium"
            >
              Load Google map
            </button>
            <button
              type="button"
              onClick={tracking ? onStopTracking : onStartTracking}
              className={`px-5 py-3 rounded-xl border transition font-medium flex items-center gap-2 ${
                tracking
                  ? 'bg-emerald-700/30 text-emerald-300 border-emerald-500'
                  : 'bg-[#1a1d29] text-gray-200 border-gray-600 hover:border-gray-400'
              }`}
            >
              <Crosshair className={`w-4 h-4 ${locating ? 'animate-spin' : ''}`} />
              {locating ? 'Locating…' : tracking ? 'Stop Live GPS' : 'Track My Location'}
            </button>
          </div>
          {geoError && (
            <p role="alert" className="text-amber-300 text-xs max-w-md">
              {geoError}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
