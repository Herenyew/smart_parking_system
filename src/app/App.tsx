import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useEffect, useState, type ReactNode } from 'react';
import { api, ApiError, AUTH_EXPIRED_EVENT, type User } from './api';
import { readStorage, writeStorage } from './storage';
import { setIntentAccount } from './idempotency';
import { loadRuntimeConfig, RuntimeConfigContext, type RuntimeConfig } from './runtime-config';
import { WelcomePage } from './components/WelcomePage';
import { LoginPage } from './components/LoginPage';
import { RegisterPage } from './components/RegisterPage';
import { ParkingMapPage } from './components/ParkingMapPage';
import { ReserveParkingPage } from './components/ReserveParkingPage';
import { ReservationConfirmationPage } from './components/ReservationConfirmationPage';
import { ParkingSessionsPage } from './components/ParkingSessionsPage';
import { NotificationsPage } from './components/NotificationsPage';
import { ProfilePage } from './components/ProfilePage';
import { SettingsPage } from './components/SettingsPage';
import { AccessPermitPage } from './components/AccessPermitPage';
import { PaymentMethodsPage } from './components/PaymentMethodsPage';

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [onboarded, setOnboarded] = useState(() => readStorage('localStorage', 'parking:onboarded') === 'true');
  const [bootError, setBootError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [sessionNotice, setSessionNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    let booting = true;
    let expired = false;
    // Subscribe before /auth/me (and before protected children mount).
    const onExpired = () => {
      if (booting) return; // An anonymous boot is expected, not an expired session.
      expired = true;
      setUser(null);
      setIntentAccount(null);
      setSessionNotice('Your session has expired. Please sign in again to continue.');
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    setLoading(true);
    setBootError('');
    // Wait for both requests before leaving boot, including when one fails early.
    // Only /auth/me 401 means anonymous; config failures must never enable registration.
    Promise.allSettled([
      loadRuntimeConfig(controller.signal),
      api<{ user: User }>('/auth/me', { signal: controller.signal }),
    ])
      .then(([runtime, account]) => {
        if (controller.signal.aborted || expired) return;
        if (runtime.status === 'rejected') throw runtime.reason;
        if (account.status === 'rejected' && !(account.reason instanceof ApiError && account.reason.status === 401)) throw account.reason;
        const currentUser = account.status === 'fulfilled' ? account.value.user : null;
        setConfig(runtime.value);
        setIntentAccount(currentUser?.id ?? null);
        setUser(currentUser);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setBootError(error instanceof Error ? error.message : 'Unable to load your account or app configuration.');
      })
      .finally(() => { if (!controller.signal.aborted) { booting = false; setLoading(false); } });
    return () => {
      controller.abort();
      window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
    };
  }, [attempt]);

  const completeOnboarding = () => {
    writeStorage('localStorage', 'parking:onboarded', 'true');
    setOnboarded(true);
  };
  const onLogin = (user: User) => { completeOnboarding(); setIntentAccount(user.id); setSessionNotice(''); setUser(user); };
  const logout = async () => { await api('/auth/logout', { method: 'POST' }); setIntentAccount(null); setUser(null); setSessionNotice(''); };
  const protect = (page: ReactNode) => user ? page : <Navigate to="/login" replace />;

  if (loading) return <div className="min-h-screen bg-[#1a1d29] text-white p-8" role="status">Loading your account and app configuration…</div>;
  if (bootError || !config) return <main className="min-h-screen bg-[#1a1d29] text-white p-8 flex flex-col items-center justify-center gap-4">
    <h1 className="text-2xl font-bold">Unable to connect</h1>
    <p role="alert">{bootError}</p>
    <p className="text-gray-300">We could not load your account or app configuration. You have not been signed out.</p>
    <button onClick={() => setAttempt((value) => value + 1)} className="bg-[#7a3a4a] rounded-xl px-6 py-3">Retry connection</button>
  </main>;
  return (
    <RuntimeConfigContext.Provider value={config}>
      <div className="min-h-screen bg-[#1a1d29]">
        <BrowserRouter>
          <Routes>
            <Route path="/" element={user ? <Navigate to="/parking-map" replace /> : onboarded ? <Navigate to="/login" replace /> : <WelcomePage onComplete={completeOnboarding} />} />
            <Route path="/login" element={user ? <Navigate to="/parking-map" replace /> : <LoginPage onLogin={onLogin} notice={sessionNotice} />} />
            <Route path="/register" element={user ? <Navigate to="/parking-map" replace /> : <RegisterPage onLogin={onLogin} />} />
            <Route path="/welcome" element={<WelcomePage onComplete={completeOnboarding} />} />
            <Route path="/parking-map" element={protect(<ParkingMapPage />)} />
            <Route path="/reserve" element={protect(<ReserveParkingPage />)} />
            <Route path="/confirmation" element={protect(<ReservationConfirmationPage />)} />
            <Route path="/sessions" element={protect(<ParkingSessionsPage />)} />
            <Route path="/notifications" element={protect(<NotificationsPage />)} />
            <Route path="/profile" element={protect(<ProfilePage onLogout={logout} />)} />
            <Route path="/settings" element={protect(<SettingsPage />)} />
            <Route path="/access-permit" element={protect(<AccessPermitPage />)} />
            <Route path="/payment-methods" element={protect(<PaymentMethodsPage />)} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </div>
    </RuntimeConfigContext.Provider>
  );
}
export default App;
