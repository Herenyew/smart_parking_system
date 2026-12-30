import { STORAGE_KEYS } from '@/constants/storageKeys';
import { readStorage, removeStorage, writeStorage } from '@/services/storage.service';

// Retain keys only while pending or uncertain, including across a page refresh.
// Only booking intent details and UUIDs are stored, scoped to the signed-in user.
let account = 'anonymous';

export function setIntentAccount(id: string | null) {
  account = id ?? 'anonymous';
}

export function acquireIntent(intent: string): { key: string; retire: () => void } {
  const slot = `${STORAGE_KEYS.INTENT_PREFIX}:${account}:${intent}`;
  const existing = readStorage('sessionStorage', slot);
  const key = existing ?? crypto.randomUUID();
  if (!existing) writeStorage('sessionStorage', slot, key);
  return {
    key,
    retire() {
      // Capture the account/slot at acquisition. A late response must not clear a
      // replacement UUID or another account's intent after logout/navigation.
      if (readStorage('sessionStorage', slot) === key) {
        removeStorage('sessionStorage', slot);
      }
    },
  };
}
