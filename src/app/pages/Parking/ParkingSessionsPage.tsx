import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Calendar, Clock, MapPin } from 'lucide-react';
import { api, ApiError } from '@/api/client';
import { BottomNavigation } from '@/components/layout/BottomNavigation';
import { useInventoryDescription } from '@/config/runtimeConfig';
import type { Reservation } from '@/models/reservation.model';
import { acquireIntent } from '@/services/idempotency.service';

type Action = 'cancel' | 'end' | 'extend';
type Selection = { id: Reservation['id']; action: Action };

export function ParkingSessionsPage() {
  const navigate = useNavigate();
  const inventoryDescription = useInventoryDescription();
  const [activeTab, setActiveTab] = useState('active');
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [actionError, setActionError] = useState('');
  const [message, setMessage] = useState('');
  const [pending, setPending] = useState(false);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [refresh, setRefresh] = useState(0);
  const readRequest = useRef<AbortController | null>(null);
  const mutation = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    readRequest.current = controller;
    setLoading(true);
    setLoadError('');
    api<{ reservations: Reservation[] }>('/reservations', { signal: controller.signal })
      .then(({ reservations }) => {
        if (!controller.signal.aborted) setReservations(reservations);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLoadError(err instanceof Error ? err.message : 'Unable to load sessions.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refresh]);

  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const handleAction = async () => {
    if (!selection || mutation.current) return;
    const { id, action } = selection;
    // Do not cancel a mutation on navigation: it may already have committed on the server.
    mutation.current = true;
    const current = reservations.find((item) => item.id === id);
    const intent = acquireIntent(`session:${id}:${action}:${current?.endTime}:${current?.duration}`);
    readRequest.current?.abort();
    setLoading(false);
    setPending(true);
    setActionError('');
    setMessage('');
    try {
      const { reservation } = await api<{ reservation: Reservation }>(`/reservations/${encodeURIComponent(String(id))}/${action}`, {
        method: 'POST', headers: { 'Idempotency-Key': intent.key },
        body: JSON.stringify(action === 'extend' ? { hours: 1 } : {}),
      });
      intent.retire();
      if (!mounted.current) return;
      setReservations((items) => items.map((item) => item.id === reservation.id ? reservation : item));
      setMessage(action === 'extend' ? 'Reservation extended by one hour. No payment was collected.' : action === 'cancel' ? 'Reservation cancelled.' : 'Session ended. Reserved duration and booking total are unchanged.');
      setSelection(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status >= 400 && err.status < 500) intent.retire();
      if (mounted.current) {
        setActionError(err instanceof Error ? err.message : 'Unable to update reservation.');
        setSelection(null);
      }
    } finally {
      mutation.current = false;
      if (mounted.current) {
        setPending(false);
        // Refresh computed statuses and availability-dependent action eligibility after every attempt.
        setRefresh((value) => value + 1);
      }
    }
  };

  const visible = reservations.filter((reservation) => activeTab === 'past'
    ? ['completed', 'cancelled', 'ended'].includes(reservation.status)
    : reservation.status === activeTab);
  const selectedReservation = reservations.find((reservation) => reservation.id === selection?.id);
  const actionLabel = selection?.action === 'extend' ? 'Extend by 1 hour' : selection?.action === 'cancel' ? 'Cancel reservation' : 'End session';

  return (
    <div className="min-h-screen bg-[#1a1d29] pb-24">
      <header className="bg-[#2a2d39] p-6 sticky top-0 z-10">
        <h1 className="text-white font-bold text-3xl mb-4">Parking Sessions</h1>
        <div className="flex gap-2" aria-label="Filter parking sessions">
          {['active', 'upcoming', 'past'].map((tab) => <button key={tab} aria-pressed={activeTab === tab} onClick={() => { setActiveTab(tab); if (!pending) setSelection(null); }} className={`flex-1 py-3 rounded-xl transition capitalize ${activeTab === tab ? 'bg-[#7a3a4a] text-white' : 'bg-[#1a1d29] text-gray-400'}`}>{tab}{tab === 'active' && reservations.some((item) => item.status === 'active') && <span className="ml-2 bg-[#d97538] text-white text-xs px-2 py-0.5 rounded-full">{reservations.filter((item) => item.status === 'active').length}</span>}</button>)}
        </div>
      </header>
      <main className="p-4 space-y-4" aria-busy={loading || pending}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button disabled={loading || pending} onClick={() => { setSelection(null); setRefresh((value) => value + 1); }} className="text-[#d97538] disabled:opacity-50">Refresh sessions</button>
          <button onClick={() => navigate('/parking-map')} className="px-4 py-2 bg-[#7a3a4a] text-white rounded-xl hover:bg-[#8a4a5a]">Reserve Parking</button>
        </div>
        <p className="text-gray-400 text-sm">{inventoryDescription} No payments are collected. Status is calculated by the server; refresh for the latest status. All times are local.</p>
        {loading && <p role="status" className="text-gray-300">Loading sessions…</p>}
        {pending && <p role="status" className="text-gray-300">Updating reservation… Leaving does not cancel this request. Check sessions before retrying; we never retry automatically and no payment is collected.</p>}
        {loadError && <p role="alert" className="text-red-400">{loadError} Use Refresh sessions to retry.</p>}
        {actionError && <p role="alert" className="text-red-400">{actionError} Review the refreshed booking before retrying.</p>}
        {message && <p role="status" className="p-4 bg-green-500/20 text-green-400 rounded-xl">{message}</p>}

        {selection && selectedReservation && <section aria-labelledby="confirm-session-action" className="bg-[#2a2d39] border border-[#7a3a4a] rounded-2xl p-6">
          <h2 id="confirm-session-action" className="text-white font-bold text-xl mb-3">{actionLabel}?</h2>
          <p className="text-gray-300 mb-3">{selectedReservation.lotName} · Spot {selectedReservation.spotId}</p>
          {selection.action === 'extend' && <p className="text-gray-400 mb-4">Add exactly one hour, subject to availability, up to four reserved hours total. New booking total: AED {(selectedReservation.total === 0 ? 0 : selectedReservation.total + 3).toFixed(2)}. The service fee is not charged twice; no payment is collected.</p>}
          {selection.action === 'end' && <p className="text-gray-400 mb-4">This releases the rest of your reserved interval. The reserved duration and booking total do not change; no refund is implied.</p>}
          {selection.action === 'cancel' && <p className="text-gray-400 mb-4">This releases your upcoming reservation. No payment or refund is processed.</p>}
          <div className="grid grid-cols-2 gap-3">
            <button disabled={pending || loading || Boolean(loadError)} onClick={() => void handleAction()} className="py-3 bg-[#7a3a4a] text-white rounded-xl disabled:opacity-50">{pending ? 'Updating…' : actionLabel}</button>
            <button disabled={pending} onClick={() => setSelection(null)} className="py-3 bg-[#1a1d29] text-gray-300 rounded-xl disabled:opacity-50">Keep reservation</button>
          </div>
        </section>}

        {!loading && !loadError && !visible.length && <div role="status" className="text-center py-12"><MapPin className="w-16 h-16 text-gray-600 mx-auto mb-4" /><p className="text-gray-400">No {activeTab === 'upcoming' ? 'upcoming reservations' : `${activeTab} parking sessions`}</p></div>}
        {!loadError && visible.map((reservation) => {
          const actionable = reservation.status === 'active' || reservation.status === 'upcoming';
          return <article key={reservation.id} className="bg-[#2a2d39] rounded-2xl p-4">
            <div className="flex items-start justify-between gap-3 mb-3">
              <div className="min-w-0"><h2 className="text-white mb-1 font-semibold">{reservation.lotName}</h2><p className="text-gray-400 text-sm">Spot {reservation.spotId}</p><p className="text-gray-500 text-xs break-all">Booking {reservation.id}</p></div>
              <span className="px-2 py-1 bg-[#7a3a4a]/20 text-gray-200 text-xs rounded-full capitalize">{reservation.status}</span>
            </div>
            <div className="space-y-2 text-gray-400 text-sm">
              <div className="flex items-center gap-2"><Calendar className="w-4 h-4 shrink-0" /><span>Start: {new Date(reservation.startTime).toLocaleString()}</span></div>
              <div className="flex items-center gap-2"><Clock className="w-4 h-4 shrink-0" /><span>End: {new Date(reservation.endTime).toLocaleString()}</span></div>
              <p>Reserved: {reservation.duration} hours · <span className="capitalize">{reservation.vehicleType}</span></p>
              <p>Booking total: <span className="text-white">AED {reservation.total.toFixed(2)}</span> · {reservation.paymentStatus === 'not_collected' ? 'Payment not collected' : reservation.paymentStatus}</p>
            </div>
            <button onClick={() => navigate(`/confirmation?id=${encodeURIComponent(String(reservation.id))}`)} className="mt-3 text-[#d97538] text-sm">View booking details</button>
            {actionable && <div className="mt-3 grid grid-cols-2 gap-2">
              <button disabled={pending || loading || reservation.duration >= 4} onClick={() => { setActionError(''); setSelection({ id: reservation.id, action: 'extend' }); }} className="py-3 bg-[#7a3a4a] text-white rounded-lg hover:bg-[#8a4a5a] font-semibold disabled:opacity-50">{reservation.duration >= 4 ? '4-hour limit reached' : 'Extend 1 hour'}</button>
              <button disabled={pending || loading} onClick={() => { setActionError(''); setSelection({ id: reservation.id, action: reservation.status === 'active' ? 'end' : 'cancel' }); }} className="py-3 bg-red-600/20 text-red-400 rounded-lg hover:bg-red-600/30 font-semibold disabled:opacity-50">{reservation.status === 'active' ? 'End Session' : 'Cancel'}</button>
            </div>}
          </article>;
        })}
      </main>
      <BottomNavigation />
    </div>
  );
}
