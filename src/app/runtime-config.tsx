import { createContext, useContext } from 'react';
import { api, ApiError } from './api';

export interface RuntimeConfig {
  environment: 'production' | 'development';
  inventoryMode: string;
  registrationEnabled: boolean;
  paymentsEnabled: false;
}

export const RuntimeConfigContext = createContext<RuntimeConfig | null>(null);

export function useRuntimeConfig(): RuntimeConfig {
  const config = useContext(RuntimeConfigContext);
  if (!config) throw new Error('Runtime configuration is not loaded.');
  return config;
}

export async function loadRuntimeConfig(signal: AbortSignal): Promise<RuntimeConfig> {
  const data = await api<unknown>('/config', { signal });
  if (typeof data !== 'object' || data === null) throw invalidConfig();
  const config = data as Record<string, unknown>;
  if ((config.environment !== 'production' && config.environment !== 'development')
    || typeof config.inventoryMode !== 'string' || !config.inventoryMode
    || typeof config.registrationEnabled !== 'boolean' || config.paymentsEnabled !== false) {
    throw invalidConfig();
  }
  return config as unknown as RuntimeConfig;
}

function invalidConfig() {
  return new ApiError('Unable to load app configuration. Please try again.', 200, 'INVALID_CONFIG');
}

export function useInventoryDescription(): string {
  const { inventoryMode } = useRuntimeConfig();
  if (inventoryMode === 'operator') return 'Operator-managed inventory. Availability reflects app reservations, not physical sensors.';
  if (inventoryMode === 'simulated') return 'Simulated parking inventory. Availability reflects app reservations, not physical sensors.';
  return 'Parking inventory is not configured. Please contact your parking operator.';
}

export const MANAGED_ACCOUNTS_NOTICE = 'Accounts are managed by your parking operator. Public registration is closed. Please email your parking operator to request an account.';
