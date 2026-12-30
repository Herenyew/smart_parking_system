import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { MapPin, Navigation, AlertCircle, ExternalLink } from 'lucide-react';
import { fetchLots } from '@/api/lots.api';
import { BottomNavigation } from '@/components/layout/BottomNavigation';
import { ParkingGoogleMap } from '@/components/parking/ParkingGoogleMap';
import { ROUTES } from '@/config/routes';
import { useInventoryDescription, useRuntimeConfig } from '@/config/runtimeConfig';
import { useGeolocation } from '@/hooks/useGeolocation';
import type { ParkingLot } from '@/models/parking.model';
import {
  buildGoogleMapsNavigationUrl,
  estimateTravelTimes,
  formatDistance,
  haversineDistanceMeters,
} from '@/utils/geo.utils';

const CATEGORIES = [
  { id: 'all', label: 'All' },
  { id: 'paid', label: 'Paid' },
  { id: 'free', label: 'Free' },
  { id: 'parking-lot', label: 'Parking Lot' },
  { id: 'street', label: 'Street' },
] as const;

export function ParkingMapPage() {
  const navigate = useNavigate();
  const { environment, inventoryMode } = useRuntimeConfig();
  const inventoryDescription = useInventoryDescription();
  const {
    position,
    tracking,
    locating,
    error: geoError,
    startTracking,
    stopTracking,
  } = useGeolocation();

  const [lots, setLots] = useState<ParkingLot[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    fetchLots(controller.signal)
      .then(({ lots }) => {
        if (controller.signal.aborted) return;
        setLots(lots);
        setSelectedId((id) =>
          lots.some((lot) => lot.id === id) ? id : lots[0]?.id ?? null,
        );
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error ? err.message : 'Unable to load parking lots.',
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [refresh]);

  const distanceByLotId = useMemo(() => {
    const map = new Map<number, number>();
    if (!position) return map;
    for (const lot of lots) {
      map.set(
        lot.id,
        haversineDistanceMeters(position, { lat: lot.lat, lng: lot.lng }),
      );
    }
    return map;
  }, [lots, position]);

  const filteredLots = useMemo(() => {
    const query = search.trim().toLowerCase();
    const matched = lots.filter(
      (lot) =>
        (selectedCategory === 'all' ||
          lot.category === selectedCategory ||
          lot.zoneType === selectedCategory) &&
        lot.name.toLowerCase().includes(query),
    );
    if (!position) return matched;
    return [...matched].sort(
      (a, b) =>
        (distanceByLotId.get(a.id) ?? Infinity) -
        (distanceByLotId.get(b.id) ?? Infinity),
    );
  }, [lots, selectedCategory, search, position, distanceByLotId]);

  const nearestLotId = position ? filteredLots[0]?.id ?? null : null;
  const selectedLot =
    filteredLots.find((lot) => lot.id === selectedId) ?? filteredLots[0];

  return (
    <div className="min-h-screen bg-[#1a1d29] relative pb-24">
      <header className="bg-[#2a2d39] p-6 sticky top-0 z-10">
        <h1 className="text-white font-bold text-3xl">
          {environment === 'development' && inventoryMode === 'simulated'
            ? 'Sharjah Parking Map'
            : 'Parking Map'}
        </h1>
        <p className="text-gray-400 text-sm mt-2">
          {inventoryDescription} Availability is a snapshot of reservations now.
        </p>
      </header>

      <ParkingGoogleMap
        selectedLot={selectedLot}
        position={position}
        tracking={tracking}
        locating={locating}
        geoError={geoError}
        onStartTracking={startTracking}
        onStopTracking={stopTracking}
      />

      <div className="p-4 space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex-1 min-w-0 bg-[#2a2d39] rounded-xl px-4 py-3 flex items-center gap-3">
            <MapPin className="w-5 h-5 text-gray-400 shrink-0" />
            <input
              aria-label="Search parking lots"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search parking"
              className="min-w-0 w-full bg-transparent text-white placeholder-gray-400 outline-none"
            />
          </div>
          <button
            aria-label="Access permits"
            onClick={() => navigate(ROUTES.ACCESS_PERMIT)}
            className="bg-[#2a2d39] p-3 rounded-xl"
          >
            <AlertCircle className="w-6 h-6 text-white" />
          </button>
        </div>

        <div className="flex gap-2 overflow-x-auto pb-2">
          {CATEGORIES.map((cat) => (
            <button
              key={cat.id}
              aria-pressed={selectedCategory === cat.id}
              onClick={() => setSelectedCategory(cat.id)}
              className={`px-4 py-2 rounded-full whitespace-nowrap transition ${
                selectedCategory === cat.id
                  ? 'bg-[#7a3a4a] text-white'
                  : 'bg-[#2a2d39] text-gray-300'
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>

        <button
          disabled={loading}
          onClick={() => setRefresh((value) => value + 1)}
          className="text-[#d97538] disabled:opacity-50"
        >
          Refresh availability
        </button>

        {loading && (
          <p role="status" className="text-gray-300">
            Loading parking lots…
          </p>
        )}
        {error && (
          <p role="alert" className="text-red-400">
            {error} Use Refresh availability to retry.
          </p>
        )}

        {!loading && !error && (
          <>
            {!filteredLots.length && (
              <p role="status" className="text-gray-400">
                No parking lots found.
              </p>
            )}
            <div className="grid sm:grid-cols-2 gap-3" aria-label="Parking lots">
              {filteredLots.map((lot) => {
                const meters = distanceByLotId.get(lot.id);
                const travel =
                  meters !== undefined ? estimateTravelTimes(meters) : null;
                return (
                  <button
                    key={lot.id}
                    onClick={() => setSelectedId(lot.id)}
                    aria-pressed={selectedLot?.id === lot.id}
                    className={`text-left bg-[#2a2d39] rounded-2xl p-4 border-2 ${
                      selectedLot?.id === lot.id
                        ? 'border-[#7a3a4a]'
                        : 'border-transparent'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-white font-semibold">{lot.name}</span>
                      {nearestLotId === lot.id && (
                        <span className="px-2 py-0.5 text-xs rounded-full bg-emerald-500/20 text-emerald-300 font-medium shrink-0">
                          Nearest
                        </span>
                      )}
                    </div>
                    <span className="text-gray-400 text-sm block mt-0.5">
                      {lot.available}/{lot.total} available now ·{' '}
                      {lot.category === 'free'
                        ? 'Free'
                        : `AED ${lot.hourlyRate}/hour + AED 1 fee`}
                    </span>
                    {meters !== undefined && travel && (
                      <span className="text-emerald-300 text-xs block mt-1">
                        {formatDistance(meters)} away · ~{travel.driveMinutes} min drive
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {selectedLot && (
              <section className="bg-[#2a2d39] rounded-3xl p-6">
                <div className="w-12 h-1 bg-gray-600 rounded-full mx-auto mb-6" />
                <h2 className="text-white font-bold text-xl mb-2">
                  {selectedLot.name}
                </h2>
                <div className="flex flex-wrap gap-2 mb-3">
                  <span
                    className={`px-2 py-1 text-xs rounded-full ${
                      selectedLot.category === 'free'
                        ? 'bg-green-500/20 text-green-400'
                        : 'bg-orange-500/20 text-orange-400'
                    }`}
                  >
                    {selectedLot.category === 'free' ? 'Free Parking' : 'Paid Zone'}
                  </span>
                  <span className="px-2 py-1 bg-purple-500/20 text-purple-400 text-xs rounded-full">
                    {selectedLot.zoneType === 'street' ? 'Street' : 'Parking Lot'}
                  </span>
                  {distanceByLotId.has(selectedLot.id) && (
                    <span className="px-2 py-1 bg-emerald-500/20 text-emerald-300 text-xs rounded-full">
                      {formatDistance(distanceByLotId.get(selectedLot.id)!)} away
                    </span>
                  )}
                </div>
                <p className="text-gray-400 mb-4">
                  Choose a future time to check availability for your full booking
                  interval.
                </p>
                <div className="grid sm:grid-cols-2 gap-3">
                  <button
                    onClick={() =>
                      navigate(`${ROUTES.RESERVE}?lotId=${selectedLot.id}`)
                    }
                    className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition flex items-center justify-center gap-2 font-semibold text-lg"
                  >
                    <Navigation className="w-5 h-5" />
                    Reserve Spot
                  </button>
                  <a
                    href={buildGoogleMapsNavigationUrl(
                      { lat: selectedLot.lat, lng: selectedLot.lng },
                      position,
                    )}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="w-full bg-[#1a1d29] border border-gray-600 text-white py-4 rounded-xl hover:border-gray-400 transition flex items-center justify-center gap-2 font-semibold text-base"
                  >
                    <ExternalLink className="w-5 h-5 text-[#d97538]" />
                    Navigate in Google Maps
                  </a>
                </div>
              </section>
            )}
          </>
        )}
      </div>
      <BottomNavigation />
    </div>
  );
}
