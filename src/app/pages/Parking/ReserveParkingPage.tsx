import { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Calendar, Clock, MapPin, Car } from 'lucide-react';
import { api, ApiError } from '@/api/client';
import { useInventoryDescription } from '@/config/runtimeConfig';
import type { ParkingLot } from '@/models/parking.model';
import type { Reservation } from '@/models/reservation.model';
import { acquireIntent } from '@/services/idempotency.service';

type Spot = { id: string; type: string; available: boolean };

function localDate(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

export function ReserveParkingPage() {
  const navigate = useNavigate();
  const inventoryDescription = useInventoryDescription();
  const [params] = useSearchParams();
  const lotId = Number(params.get('lotId'));
  const [initialStart] = useState(() => {
    const date = new Date();
    date.setHours(date.getHours() + 1, 0, 0, 0);
    return date;
  });
  const [selectedDate, setSelectedDate] = useState(localDate(initialStart));
  const [selectedTime, setSelectedTime] = useState(`${String(initialStart.getHours()).padStart(2, '0')}:00`);
  const [duration, setDuration] = useState(2);
  const [selectedSpot, setSelectedSpot] = useState('');
  const [vehicleType, setVehicleType] = useState('sedan');
  const [lot, setLot] = useState<ParkingLot | null>(null);
  const [lotLoading, setLotLoading] = useState(true);
  const [lotError, setLotError] = useState('');
  const [spotResult, setSpotResult] = useState<{ key: string; spots: Spot[] } | null>(null);
  const [spotError, setSpotError] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const submission = useRef(false);
  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLotLoading(true);
    setLotError('');
    setLot(null);
    if (!Number.isInteger(lotId) || lotId < 1) {
      setLotError('Choose a parking lot from the map first.');
      setLotLoading(false);
      return () => controller.abort();
    }
    api<{ lots: ParkingLot[] }>('/lots', { signal: controller.signal })
      .then(({ lots }) => {
        if (controller.signal.aborted) return;
        const selected = lots.find((item) => item.id === lotId);
        if (!selected) throw new Error('Parking lot not found. Choose another lot from the map.');
        setLot(selected);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLotError(err instanceof Error ? err.message : 'Unable to load parking lot.');
      })
      .finally(() => { if (!controller.signal.aborted) setLotLoading(false); });
    return () => controller.abort();
  }, [lotId, refresh]);


  const start = new Date(`${selectedDate}T${selectedTime}`);
  const validStart = Boolean(selectedDate && selectedTime) && Number.isFinite(start.getTime()) && start.getTime() > Date.now();
  const startTime = validStart ? start.toISOString() : '';
  const currentLot = lot?.id === lotId ? lot : null;
  const spotKey = `${lotId}|${startTime}|${duration}|${refresh}`;

  useEffect(() => {
    const controller = new AbortController();
    setSelectedSpot('');
    setSpotResult(null);
    setSpotError('');
    if (!currentLot || !startTime) return () => controller.abort();
    api<{ spots: Spot[] }>(`/lots/${lotId}/spots?start=${encodeURIComponent(startTime)}&duration=${duration}`, { signal: controller.signal })
      .then(({ spots }) => {
        if (!controller.signal.aborted) setSpotResult({ key: spotKey, spots });
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setSpotError(err instanceof Error ? err.message : 'Unable to load parking spots.');
      });
    return () => controller.abort();
  }, [currentLot, lotId, startTime, duration, spotKey]);

  const spots = spotResult?.key === spotKey ? spotResult.spots : [];
  const spotsReady = spotResult?.key === spotKey && !spotError;
  const selectedAvailable = spots.some((spot) => spot.id === selectedSpot && spot.available);
  const paid = currentLot?.category === 'paid';
  const parkingFee = paid ? duration * 3 : 0;
  const serviceFee = paid ? 1 : 0;

  const handleReserve = async () => {
    if (submission.current) return;
    setSubmitError('');
    if (!currentLot || !validStart || !Number.isInteger(duration) || duration < 1 || duration > 4 || !spotsReady || !selectedAvailable) {
      setSubmitError('Choose a future local date and time, duration of 1–4 hours, and an available spot.');
      return;
    }
    const body = JSON.stringify({ lotId, spotId: selectedSpot, startTime, duration, vehicleType });
    const intent = acquireIntent(`reservation:${body}`);
    submission.current = true;
    setSubmitting(true);
    try {
      const { reservation } = await api<{ reservation: Reservation }>('/reservations', {
        method: 'POST', headers: { 'Idempotency-Key': intent.key },
        body,
      });
      intent.retire();
      if (mounted.current) navigate('/confirmation', { state: { reservation } });
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status >= 400 && err.status < 500) intent.retire();
      if (mounted.current) {
        const uncertain = err instanceof ApiError && (err.status === 0 || err.status >= 500 || err.code === 'INVALID_RESPONSE');
        setSubmitError(`${err instanceof Error ? err.message : 'Unable to reserve parking.'}${uncertain ? ' Your booking may have been saved. Check Parking Sessions first. Retrying the same details uses the same booking key to prevent a duplicate booking. No payment is collected.' : ''}`);
        // Only invalidate availability on a definitive conflict; preserve the intent on network errors.
        if (err instanceof ApiError && err.status === 409) setRefresh((value) => value + 1);
      }
    } finally {
      submission.current = false;
      if (mounted.current) setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#1a1d29]">
      <header className="bg-[#2a2d39] p-6 flex items-center justify-between sticky top-0 z-10">
        <button disabled={submitting} aria-label="Go back" onClick={() => navigate(-1)} className="text-white"><ArrowLeft className="w-6 h-6" /></button>
        <h1 className="text-white font-bold text-2xl">Reserve Parking</h1><div className="w-6" />
      </header>
      <form onSubmit={(event) => { event.preventDefault(); void handleReserve(); }} className="p-6 space-y-6" aria-busy={submitting}>
        {lotLoading && <p role="status" className="text-gray-300">Loading parking area…</p>}
        {lotError && <div role="alert" className="text-red-400">{lotError} <button type="button" disabled={submitting} onClick={() => setRefresh((value) => value + 1)} className="underline disabled:opacity-50">Retry</button></div>}
        <button type="button" disabled={submitting} onClick={() => navigate('/parking-map')} className="text-[#d97538] disabled:opacity-50">Choose another parking area</button>
        {currentLot && <section className="bg-[#2a2d39] rounded-2xl p-6">
          <h2 className="text-white mb-4 font-bold text-xl">Parking Area</h2>
          <div className="flex items-start gap-3"><div className="w-10 h-10 bg-[#7a3a4a] rounded-full flex items-center justify-center shrink-0"><MapPin className="w-5 h-5 text-white" /></div>
            <div><h3 className="text-white mb-1">{currentLot.name}</h3><p className="text-gray-400">{paid ? 'Paid Zone · AED 3/hour + AED 1 service fee' : 'Free Parking · No fees'}</p><p className="text-gray-400 text-sm mt-2">{inventoryDescription} Availability below is for your selected interval.</p></div>
          </div>
        </section>}

        <fieldset disabled={submitting || !currentLot || lotLoading} className="space-y-6 disabled:opacity-60">
          <legend className="sr-only">Booking details</legend>
          <section>
            <h2 className="text-white mb-3 font-bold text-xl">Select Date & Time</h2>
            <p className="text-gray-400 text-sm mb-3">Times use your device’s local timezone ({Intl.DateTimeFormat().resolvedOptions().timeZone}).</p>
            <div className="grid grid-cols-2 gap-4">
              <div className="bg-[#2a2d39] rounded-xl p-4 min-w-0"><label htmlFor="booking-date" className="text-gray-400 text-sm mb-2 block font-semibold">Date</label><div className="flex items-center gap-2"><Calendar className="w-5 h-5 text-[#d97538] shrink-0" /><input id="booking-date" type="date" required value={selectedDate} min={localDate(new Date())} onChange={(e) => setSelectedDate(e.target.value)} className="min-w-0 w-full bg-transparent text-white outline-none text-lg font-semibold [color-scheme:dark]" /></div></div>
              <div className="bg-[#2a2d39] rounded-xl p-4 min-w-0"><label htmlFor="booking-time" className="text-gray-400 text-sm mb-2 block font-semibold">Time</label><div className="flex items-center gap-2"><Clock className="w-5 h-5 text-[#d97538] shrink-0" /><input id="booking-time" type="time" required value={selectedTime} onChange={(e) => setSelectedTime(e.target.value)} className="min-w-0 w-full bg-transparent text-white outline-none text-lg font-semibold [color-scheme:dark]" /></div></div>
            </div>
            {!validStart && <p role="alert" className="text-red-400 mt-2">Select a date and time in the future.</p>}
          </section>
          <section><h2 className="text-white mb-3">Duration</h2><div className="grid grid-cols-4 gap-3">{[1, 2, 3, 4].map((hours) => <button type="button" key={hours} aria-pressed={duration === hours} onClick={() => setDuration(hours)} className={`py-3 rounded-xl transition ${duration === hours ? 'bg-[#7a3a4a] text-white' : 'bg-[#2a2d39] text-gray-400'}`}>{hours}h</button>)}</div></section>
          <section><h2 className="text-white mb-3">Vehicle Type</h2><div className="grid grid-cols-3 gap-3">{['sedan', 'suv', 'truck'].map((vehicle) => <button type="button" key={vehicle} aria-pressed={vehicleType === vehicle} onClick={() => setVehicleType(vehicle)} className={`p-4 rounded-xl transition ${vehicleType === vehicle ? 'bg-[#7a3a4a] text-white' : 'bg-[#2a2d39] text-gray-400'}`}><Car className="w-6 h-6 mx-auto mb-2" /><span className="text-sm">{vehicle === 'suv' ? 'SUV' : vehicle === 'sedan' ? 'Sedan' : 'Truck'}</span></button>)}</div></section>
          <section>
            <h2 className="text-white mb-3">Choose Parking Spot</h2>
            <div className="bg-[#2a2d39] rounded-2xl p-4" aria-busy={Boolean(currentLot && validStart && !spotsReady && !spotError)}>
              {currentLot && validStart && !spotsReady && !spotError && <p role="status" className="text-gray-300">Checking availability…</p>}
              {spotError && <p role="alert" className="text-red-400">{spotError}</p>}
              <button type="button" onClick={() => setRefresh((value) => value + 1)} className="text-[#d97538] mb-3">Refresh spots</button>
              <div className="grid grid-cols-4 gap-3">{spots.map((spot) => <button type="button" key={spot.id} onClick={() => setSelectedSpot(spot.id)} disabled={!spot.available || !spotsReady} aria-pressed={selectedSpot === spot.id} aria-label={`${spot.id}, ${spot.type}, ${spot.available ? 'available' : 'unavailable'}`} className={`aspect-square rounded-lg flex flex-col items-center justify-center text-sm transition ${!spot.available ? 'bg-gray-700 text-gray-500 cursor-not-allowed' : selectedSpot === spot.id ? 'bg-[#7a3a4a] text-white' : 'bg-[#3a3d49] text-gray-300 hover:bg-[#4a4d59]'}`}><Car className="w-5 h-5 mb-1" />{spot.id}</button>)}</div>
              {spotsReady && !spots.some((spot) => spot.available) && <p role="status" className="text-gray-300">No spots available for this interval. Try another time or lot.</p>}
              <p className="text-gray-400 text-sm mt-4">All spots are standard. Dark gray: unavailable · Burgundy: selected. No accessibility, charging, or size restrictions are modeled.</p>
            </div>
          </section>
        </fieldset>

        {currentLot && <section className="bg-[#2a2d39] rounded-2xl p-4">
          <h2 className="text-white mb-3 font-bold text-lg">Reservation Summary</h2>
          <dl className="space-y-2 text-gray-400">
            <div className="flex justify-between gap-3"><dt>Parking Spot</dt><dd className="text-white">{selectedAvailable ? selectedSpot : 'Choose a spot'}</dd></div>
            <div className="flex justify-between gap-3"><dt>Local Date & Time</dt><dd className="text-white text-right">{selectedDate} at {selectedTime}</dd></div>
            <div className="flex justify-between"><dt>Duration</dt><dd className="text-white">{duration} hours</dd></div>
            <div className="flex justify-between"><dt>Vehicle</dt><dd className="text-white capitalize">{vehicleType}</dd></div>
            <div className="flex justify-between border-t border-gray-700 pt-3"><dt>Parking Fee</dt><dd className="text-white">AED {parkingFee.toFixed(2)}</dd></div>
            <div className="flex justify-between"><dt>Service Fee</dt><dd className="text-white">AED {serviceFee.toFixed(2)}</dd></div>
            <div className="flex justify-between font-bold text-lg"><dt className="text-white">Estimated Total</dt><dd className="text-[#d97538]">AED {(parkingFee + serviceFee).toFixed(2)}</dd></div>
          </dl>
        </section>}
        <p className="text-yellow-500 text-sm">No payment is collected. The server confirms availability and the final booking total when you reserve.</p>
        {submitError && <p role="alert" className="text-red-400">{submitError}</p>}
        <button type="submit" disabled={submitting || lotLoading || !currentLot || !validStart || !spotsReady || !selectedAvailable} className="w-full bg-[#7a3a4a] text-white py-4 rounded-xl hover:bg-[#8a4a5a] transition font-semibold text-lg disabled:opacity-50 disabled:cursor-not-allowed">{submitting ? 'Reserving…' : 'Reserve Spot'}</button>
        <button type="button" onClick={() => navigate('/sessions')} className="text-[#d97538]">Check Parking Sessions</button>
        {submitting && <p role="status" className="text-gray-300">Submitting your reservation… Leaving this page does not cancel the request. Check Parking Sessions before booking again. No payment is collected and we never retry automatically.</p>}
      </form>
    </div>
  );
}
