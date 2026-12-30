import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { MapPin, Navigation, AlertCircle } from 'lucide-react';
import { api } from '@/api/client';
import { BottomNavigation } from '@/components/layout/BottomNavigation';
import { useInventoryDescription, useRuntimeConfig } from '@/config/runtimeConfig';
import type { ParkingLot } from '@/models/parking.model';

export function ParkingMapPage() {
  const navigate = useNavigate();
  const { environment, inventoryMode } = useRuntimeConfig();
  const inventoryDescription = useInventoryDescription();
  const [mapConsent, setMapConsent] = useState(false);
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
    api<{ lots: ParkingLot[] }>('/lots', { signal: controller.signal })
      .then(({ lots }) => {
        if (controller.signal.aborted) return;
        setLots(lots);
        setSelectedId((id) => lots.some((lot) => lot.id === id) ? id : lots[0]?.id ?? null);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load parking lots.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refresh]);

  const categories = [
    { id: 'all', label: 'All' },
    { id: 'paid', label: 'Paid' },
    { id: 'free', label: 'Free' },
    { id: 'parking-lot', label: 'Parking Lot' },
    { id: 'street', label: 'Street' },
  ];
  const filteredLots = lots.filter((lot) =>
    (selectedCategory === 'all' || lot.category === selectedCategory || lot.zoneType === selectedCategory)
    && lot.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const selectedLot = filteredLots.find((lot) => lot.id === selectedId) ?? filteredLots[0];

  return (
    <div className="min-h-screen bg-[#1a1d29] relative pb-24">
      <header className="bg-[#2a2d39] p-6 sticky top-0 z-10">
        <h1 className="text-white font-bold text-3xl">{environment === 'development' && inventoryMode === 'simulated' ? 'Sharjah Parking Map' : 'Parking Map'}</h1>
        <p className="text-gray-400 text-sm mt-2">{inventoryDescription} Availability is a snapshot of reservations now.</p>
      </header>

      <section aria-label="Optional Google map" className="h-80 sm:h-96 relative bg-[#2a2d39]">
        {mapConsent && selectedLot ? <>
          <iframe
            title="Selected parking area reference map"
            src={`https://www.google.com/maps?q=${encodeURIComponent(`${selectedLot.lat},${selectedLot.lng}`)}&output=embed`}
            width="100%" height="100%" style={{ border: 0 }} allowFullScreen
            referrerPolicy="no-referrer" className="grayscale"
          />
          <button onClick={() => setMapConsent(false)} className="absolute top-3 right-3 bg-[#2a2d39] text-white px-4 py-2 rounded-xl">Hide Google map</button>
          <p className="absolute bottom-3 left-3 right-3 bg-black/80 rounded-lg px-3 py-2 text-gray-200 text-xs pointer-events-none">Area reference only. No live location or walking-distance tracking.</p>
        </> : <div className="h-full flex flex-col items-center justify-center gap-4 p-6 text-center">
          <MapPin className="w-10 h-10 text-[#d97538]" aria-hidden="true" />
          <p id="map-privacy-notice" className="text-gray-300 max-w-lg">The map is optional. Loading it sends a request to Google, sharing your IP address, browser information, and the selected parking area's coordinates. You can browse lots and book without loading the map.</p>
          <button disabled={!selectedLot} aria-describedby="map-privacy-notice" onClick={() => setMapConsent(true)} className="bg-[#7a3a4a] text-white px-6 py-3 rounded-xl disabled:opacity-50">Load Google map</button>
        </div>}
      </section>

      <div className="p-4 space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex-1 min-w-0 bg-[#2a2d39] rounded-xl px-4 py-3 flex items-center gap-3">
            <MapPin className="w-5 h-5 text-gray-400 shrink-0" />
            <input aria-label="Search parking lots" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search parking" className="min-w-0 w-full bg-transparent text-white placeholder-gray-400 outline-none" />
          </div>
          <button aria-label="Access permits" onClick={() => navigate('/access-permit')} className="bg-[#2a2d39] p-3 rounded-xl"><AlertCircle className="w-6 h-6 text-white" /></button>
        </div>
        <div className="flex gap-2 overflow-x-auto pb-2">
          {categories.map((cat) => (
            <button key={cat.id} aria-pressed={selectedCategory === cat.id} onClick={() => setSelectedCategory(cat.id)} className={`px-4 py-2 rounded-full whitespace-nowrap transition ${selectedCategory === cat.id ? 'bg-[#7a3a4a] text-white' : 'bg-[#2a2d39] text-gray-300'}`}>{cat.label}</button>
          ))}
        </div>
        <button disabled={loading} onClick={() => setRefresh((value) => value + 1)} className="text-[#d97538] disabled:opacity-50">Refresh availability</button>
        {loading && <p role="status" className="text-gray-300">Loading parking lots…</p>}
        {error && <p role="alert" className="text-red-400">{error} Use Refresh availability to retry.</p>}
        {!loading && !error && (
          <>
            {!filteredLots.length && <p role="status" className="text-gray-400">No parking lots found.</p>}
            <div className="grid sm:grid-cols-2 gap-3" aria-label="Parking lots">
              {filteredLots.map((lot) => (
                <button key={lot.id} onClick={() => setSelectedId(lot.id)} aria-pressed={selectedLot?.id === lot.id} className={`text-left bg-[#2a2d39] rounded-2xl p-4 border-2 ${selectedLot?.id === lot.id ? 'border-[#7a3a4a]' : 'border-transparent'}`}>
                  <span className="text-white block font-semibold">{lot.name}</span>
                  <span className="text-gray-400 text-sm">{lot.available}/{lot.total} available now · {lot.category === 'free' ? 'Free' : `AED ${lot.hourlyRate}/hour + AED 1 fee`}</span>
                </button>
              ))}
            </div>
            {selectedLot && (
              <section className="bg-[#2a2d39] rounded-3xl p-6">
                <div className="w-12 h-1 bg-gray-600 rounded-full mx-auto mb-6" />
                <h2 className="text-white font-bold text-xl mb-2">{selectedLot.name}</h2>
                <div className="flex flex-wrap gap-2 mb-3">
                  <span className={`px-2 py-1 text-xs rounded-full ${selectedLot.category === 'free' ? 'bg-green-500/20 text-green-400' : 'bg-orange-500/20 text-orange-400'}`}>{selectedLot.category === 'free' ? 'Free Parking' : 'Paid Zone'}</span>
                  <span className="px-2 py-1 bg-purple-500/20 text-purple-400 text-xs rounded-full">{selectedLot.zoneType === 'street' ? 'Street' : 'Parking Lot'}</span>
                </div>
                <p className="text-gray-400 mb-4">Choose a future time to check availability for your full booking interval.</p>
                <button onClick={() => navigate(`/reserve?lotId=${selectedLot.id}`)} className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition flex items-center justify-center gap-2 font-semibold text-lg"><Navigation className="w-5 h-5" />Reserve Spot</button>
              </section>
            )}
          </>
        )}
      </div>
      <BottomNavigation />
    </div>
  );
}
