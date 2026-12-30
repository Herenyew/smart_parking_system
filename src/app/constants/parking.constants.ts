export const MANAGED_ACCOUNTS_NOTICE =
  'Accounts are managed by your parking operator. Public registration is closed. Please email your parking operator to request an account.';

export const SESSION_EXPIRED_MESSAGE =
  'Your session has expired. Please sign in again to continue.';

export const INVENTORY_DESCRIPTIONS = {
  operator:
    'Operator-managed inventory. Availability reflects app reservations, not physical sensors.',
  simulated:
    'Simulated parking inventory. Availability reflects app reservations, not physical sensors.',
  unconfigured:
    'Parking inventory is not configured. Please contact your parking operator.',
} as const;
