import { createContext, useContext } from 'react';
import { INVENTORY_DESCRIPTIONS } from '@/constants/parking.constants';
import type { RuntimeConfig } from '@/models/config.model';

export const RuntimeConfigContext = createContext<RuntimeConfig | null>(null);

export function useRuntimeConfig(): RuntimeConfig {
  const config = useContext(RuntimeConfigContext);
  if (!config) throw new Error('Runtime configuration is not loaded.');
  return config;
}

export function useInventoryDescription(): string {
  const { inventoryMode } = useRuntimeConfig();
  if (inventoryMode === 'operator') return INVENTORY_DESCRIPTIONS.operator;
  if (inventoryMode === 'simulated') return INVENTORY_DESCRIPTIONS.simulated;
  return INVENTORY_DESCRIPTIONS.unconfigured;
}
