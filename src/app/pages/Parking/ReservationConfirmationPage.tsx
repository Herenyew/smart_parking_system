import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle, MapPin, Calendar, Clock, Car, Navigation, ArrowLeft } from 'lucide-react';
import { api } from '@/api/client';
import { useInventoryDescription } from '@/config/runtimeConfig';
import type { Reservation } from '@/models/reservation.model';

export function ReservationConfirmationPage() {
  const navigate = useNavigate();
  const inventoryDescription = useInventoryDescription();
  const location = useLocation();
  const [params] = useSearchParams();
  const stateReservation = (location.state as { reservation?: Reservation } | null)?.reservation;
  const id = params.get('id') || (stateReservation ? String(stateReservation.id) : '');
  const [result, setResult] = useState<{ id: string; reservation: Reservation } | null>(null);
  const [loading, setLoading] = useState(Boolean(id));
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setResult(null);
    setError('');
    setLoading(Boolean(id));
    if (!id) return () => controller.abort();
    // There is no single-reservation endpoint; verify ownership and current details via the list.
    api<{ reservations: Reservation[] }>('/reservations', { signal: controller.signal })
      .then(({ reservations }) => {
        if (controller.signal.aborted) return;
        const reservation = reservations.find((item) => String(item.id) === id);
        if (!reservation) throw new Error('Reservation not found. Open your sessions to find your bookings.');
        setResult({ id, reservation });
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to load reservation.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id, refresh]);

  const reservation = result?.id === id ? result.reservation : null;
  const reserved = reservation?.status === 'upcoming' || reservation?.status === 'active';

  return (
    <div className="min-h-screen bg-[#1a1d29] flex items-center justify-center p-6">
      <div className="w-full max-w-md">
        <header className="bg-[#2a2d39] p-6 flex items-center justify-between">
          <button aria-label="View parking sessions" onClick={() => navigate('/sessions')} className="text-white"><ArrowLeft className="w-6 h-6" /></button>
          <h1 className="text-white font-bold text-2xl">Reservation</h1><div className="w-6" />
        </header>
        <div className="py-6 space-y-6">
          {loading && <p role="status" className="text-gray-300">Loading reservation…</p>}
          {error && <div role="alert" className="text-red-400">{error} <button onClick={() => setRefresh((value) => value + 1)} className="underline">Retry</button></div>}
          {!id && <p role="status" className="text-gray-300">No reservation selected. View your sessions to find your booking.</p>}
          {reservation && !loading && !error && <>
            <div className="flex flex-col items-center text-center mb-8">
              <div className="w-24 h-24 bg-green-500/20 rounded-full flex items-center justify-center mb-4"><CheckCircle className="w-12 h-12 text-green-500" /></div>
              <h2 className="text-white mb-2 font-bold text-3xl">{reserved ? 'Reservation Confirmed!' : 'Reservation Details'}</h2>
              <p className="text-gray-400 text-lg capitalize">Status: {reservation.status}</p>
            </div>
            <section className="bg-[#2a2d39] rounded-2xl p-6">
              <div className="text-center mb-6"><h3 className="text-gray-400 text-sm mb-1">Booking ID</h3><p className="text-white break-all">{reservation.id}</p></div>
              <div className="space-y-4">
                <div className="flex items-start gap-3"><div className="w-10 h-10 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center shrink-0"><MapPin className="w-5 h-5 text-[#d97538]" /></div><div><h3 className="text-gray-400 text-sm">Location</h3><p className="text-white">{reservation.lotName}</p><p className="text-gray-400 text-sm">Spot {reservation.spotId}</p></div></div>
                <div className="flex items-start gap-3"><div className="w-10 h-10 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center shrink-0"><Calendar className="w-5 h-5 text-[#d97538]" /></div><div><h3 className="text-gray-400 text-sm">Start (local time)</h3><p className="text-white">{new Date(reservation.startTime).toLocaleString()}</p></div></div>
                <div className="flex items-start gap-3"><div className="w-10 h-10 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center shrink-0"><Clock className="w-5 h-5 text-[#d97538]" /></div><div><h3 className="text-gray-400 text-sm">End (local time)</h3><p className="text-white">{new Date(reservation.endTime).toLocaleString()}</p><p className="text-gray-400 text-sm">Reserved duration: {reservation.duration} hours</p></div></div>
                <div className="flex items-start gap-3"><div className="w-10 h-10 bg-[#7a3a4a]/20 rounded-full flex items-center justify-center shrink-0"><Car className="w-5 h-5 text-[#d97538]" /></div><div><h3 className="text-gray-400 text-sm">Vehicle</h3><p className="text-white capitalize">{reservation.vehicleType}</p></div></div>
              </div>
              <div className="mt-6 pt-6 border-t border-gray-700">
                <h3 className="text-white font-semibold mb-3 text-lg">Booking Cost</h3>
                <dl className="space-y-2 text-sm">
                  <div className="flex justify-between text-gray-400"><dt>Parking Fee ({reservation.duration} hrs)</dt><dd className="text-white">AED {(reservation.total === 0 ? 0 : reservation.total - 1).toFixed(2)}</dd></div>
                  <div className="flex justify-between text-gray-400"><dt>Service Fee</dt><dd className="text-white">AED {(reservation.total === 0 ? 0 : 1).toFixed(2)}</dd></div>
                  <div className="flex justify-between text-lg font-bold pt-2 border-t border-gray-700"><dt className="text-white">Booking Total</dt><dd className="text-[#d97538]">AED {reservation.total.toFixed(2)}</dd></div>
                  <div className="flex justify-between text-gray-400"><dt>Payment Status</dt><dd>{reservation.paymentStatus === 'not_collected' ? 'Not collected' : reservation.paymentStatus}</dd></div>
                </dl>
                <p className="text-yellow-500 text-sm mt-4">No payment has been collected. No email or entry QR code is issued. {inventoryDescription}</p>
              </div>
            </section>
          </>}
          <div className="space-y-3">
            <button onClick={() => navigate('/sessions')} className="w-full py-4 bg-[#7a3a4a] text-white rounded-xl hover:bg-[#8a4a5a] transition font-semibold text-lg">View Sessions</button>
            <button onClick={() => navigate('/parking-map')} className="w-full py-4 bg-[#2a2d39] text-white rounded-xl hover:bg-[#3a3d49] transition flex items-center justify-center gap-2 font-semibold"><Navigation className="w-5 h-5" />Back to Parking Map</button>
          </div>
        </div>
      </div>
    </div>
  );
}
