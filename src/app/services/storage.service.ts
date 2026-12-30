// Storage may be blocked by browser privacy settings. Keep the app usable in memory.
const memory = new Map<string, string>();
type Store = 'localStorage' | 'sessionStorage';

export function readStorage(store: Store, key: string): string | null {
  if (memory.has(`${store}:${key}`)) return memory.get(`${store}:${key}`)!;
  try {
    return window[store].getItem(key);
  } catch {
    return memory.get(`${store}:${key}`) ?? null;
  }
}

export function writeStorage(store: Store, key: string, value: string): void {
  memory.set(`${store}:${key}`, value);
  try {
    window[store].setItem(key, value);
  } catch {
    /* Memory remains available. */
  }
}

export function removeStorage(store: Store, key: string): void {
  memory.delete(`${store}:${key}`);
  try {
    window[store].removeItem(key);
  } catch {
    /* Storage is unavailable. */
  }
}
