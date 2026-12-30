import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import type { ReactNode } from 'react';
import { ROUTES } from '@/config/routes';
import { RuntimeConfigContext } from '@/config/runtimeConfig';
import { useAuth } from '@/hooks/useAuth';
import { ErrorState } from '@/components/common/ErrorState';
import { LoadingScreen } from '@/components/common/LoadingScreen';
import { ProtectedRoute } from '@/components/common/ProtectedRoute';
import { WelcomePage } from '@/pages/Auth/WelcomePage';
import { LoginPage } from '@/pages/Auth/LoginPage';
import { RegisterPage } from '@/pages/Auth/RegisterPage';
import { ParkingMapPage } from '@/pages/Parking/ParkingMapPage';
import { ReserveParkingPage } from '@/pages/Parking/ReserveParkingPage';
import { ReservationConfirmationPage } from '@/pages/Parking/ReservationConfirmationPage';
import { ParkingSessionsPage } from '@/pages/Parking/ParkingSessionsPage';
import { AccessPermitPage } from '@/pages/Parking/AccessPermitPage';
import { NotificationsPage } from '@/pages/Notifications/NotificationsPage';
import { ProfilePage } from '@/pages/Account/ProfilePage';
import { SettingsPage } from '@/pages/Account/SettingsPage';
import { PaymentMethodsPage } from '@/pages/Account/PaymentMethodsPage';

function App() {
  const {
    user,
    loading,
    config,
    onboarded,
    bootError,
    sessionNotice,
    completeOnboarding,
    onLogin,
    logout,
    retryBoot,
  } = useAuth();

  const protect = (page: ReactNode) => (
    <ProtectedRoute isAuthenticated={Boolean(user)}>{page}</ProtectedRoute>
  );

  if (loading) return <LoadingScreen />;
  if (bootError || !config) return <ErrorState message={bootError} onRetry={retryBoot} />;

  return (
    <RuntimeConfigContext.Provider value={config}>
      <div className="min-h-screen bg-[#1a1d29]">
        <BrowserRouter>
          <Routes>
            <Route
              path={ROUTES.HOME}
              element={
                user ? (
                  <Navigate to={ROUTES.PARKING_MAP} replace />
                ) : onboarded ? (
                  <Navigate to={ROUTES.LOGIN} replace />
                ) : (
                  <WelcomePage onComplete={completeOnboarding} />
                )
              }
            />
            <Route
              path={ROUTES.LOGIN}
              element={
                user ? (
                  <Navigate to={ROUTES.PARKING_MAP} replace />
                ) : (
                  <LoginPage onLogin={onLogin} notice={sessionNotice} />
                )
              }
            />
            <Route
              path={ROUTES.REGISTER}
              element={
                user ? (
                  <Navigate to={ROUTES.PARKING_MAP} replace />
                ) : (
                  <RegisterPage onLogin={onLogin} />
                )
              }
            />
            <Route
              path={ROUTES.WELCOME}
              element={<WelcomePage onComplete={completeOnboarding} />}
            />
            <Route path={ROUTES.PARKING_MAP} element={protect(<ParkingMapPage />)} />
            <Route path={ROUTES.RESERVE} element={protect(<ReserveParkingPage />)} />
            <Route
              path={ROUTES.CONFIRMATION}
              element={protect(<ReservationConfirmationPage />)}
            />
            <Route path={ROUTES.SESSIONS} element={protect(<ParkingSessionsPage />)} />
            <Route path={ROUTES.NOTIFICATIONS} element={protect(<NotificationsPage />)} />
            <Route path={ROUTES.PROFILE} element={protect(<ProfilePage onLogout={logout} />)} />
            <Route path={ROUTES.SETTINGS} element={protect(<SettingsPage />)} />
            <Route path={ROUTES.ACCESS_PERMIT} element={protect(<AccessPermitPage />)} />
            <Route path={ROUTES.PAYMENT_METHODS} element={protect(<PaymentMethodsPage />)} />
            <Route path="*" element={<Navigate to={ROUTES.HOME} replace />} />
          </Routes>
        </BrowserRouter>
      </div>
    </RuntimeConfigContext.Provider>
  );
}

export default App;
