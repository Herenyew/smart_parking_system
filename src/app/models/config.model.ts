export interface RuntimeConfig {
  environment: 'production' | 'development';
  inventoryMode: string;
  registrationEnabled: boolean;
  paymentsEnabled: false;
}
