import { api, ApiError } from '@/api/client';
import type { RuntimeConfig } from '@/models/config.model';

function invalidConfig() {
  return new ApiError(
    'Unable to load app configuration. Please try again.',
    200,
    'INVALID_CONFIG',
  );
}

export async function loadRuntimeConfig(signal: AbortSignal): Promise<RuntimeConfig> {
  const data = await api<unknown>('/config', { signal });
  if (typeof data !== 'object' || data === null) throw invalidConfig();
  const config = data as Record<string, unknown>;
  if (
    (config.environment !== 'production' && config.environment !== 'development') ||
    typeof config.inventoryMode !== 'string' ||
    !config.inventoryMode ||
    typeof config.registrationEnabled !== 'boolean' ||
    config.paymentsEnabled !== false
  ) {
    throw invalidConfig();
  }
  return config as unknown as RuntimeConfig;
}
