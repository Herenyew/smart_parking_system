import { useEffect, useState } from 'react';
import { fetchCurrentUser, logoutUser } from '@/api/auth.api';
import { ApiError, AUTH_EXPIRED_EVENT } from '@/api/client';
import { loadRuntimeConfig } from '@/api/config.api';
import { SESSION_EXPIRED_MESSAGE } from '@/constants/parking.constants';
import { STORAGE_KEYS } from '@/constants/storageKeys';
import type { RuntimeConfig } from '@/models/config.model';
import type { User } from '@/models/user.model';
import { setIntentAccount } from '@/services/idempotency.service';
import { readStorage, writeStorage } from '@/services/storage.service';

export function useAuth() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [onboarded, setOnboarded] = useState(
    () => readStorage('localStorage', STORAGE_KEYS.ONBOARDED) === 'true',
  );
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
      setSessionNotice(SESSION_EXPIRED_MESSAGE);
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
    setLoading(true);
    setBootError('');
    // Wait for both requests before leaving boot, including when one fails early.
    // Only /auth/me 401 means anonymous; config failures must never enable registration.
    Promise.allSettled([
      loadRuntimeConfig(controller.signal),
      fetchCurrentUser(controller.signal),
    ])
      .then(([runtime, account]) => {
        if (controller.signal.aborted || expired) return;
        if (runtime.status === 'rejected') throw runtime.reason;
        if (
          account.status === 'rejected' &&
          !(account.reason instanceof ApiError && account.reason.status === 401)
        ) {
          throw account.reason;
        }
        const currentUser = account.status === 'fulfilled' ? account.value.user : null;
        setConfig(runtime.value);
        setIntentAccount(currentUser?.id ?? null);
        setUser(currentUser);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setBootError(
            error instanceof Error
              ? error.message
              : 'Unable to load your account or app configuration.',
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          booting = false;
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
      window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
    };
  }, [attempt]);

  const completeOnboarding = () => {
    writeStorage('localStorage', STORAGE_KEYS.ONBOARDED, 'true');
    setOnboarded(true);
  };

  const onLogin = (nextUser: User) => {
    completeOnboarding();
    setIntentAccount(nextUser.id);
    setSessionNotice('');
    setUser(nextUser);
  };

  const logout = async () => {
    await logoutUser();
    setIntentAccount(null);
    setUser(null);
    setSessionNotice('');
  };

  const retryBoot = () => setAttempt((value) => value + 1);

  return {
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
  };
}
