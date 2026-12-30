import { MapPin, CalendarDays, Bell, User, type LucideIcon } from 'lucide-react';
import { ROUTES } from '@/config/routes';

export interface BottomNavItem {
  icon: LucideIcon;
  label: string;
  path: string;
}

// Maximum of 4 bottom navigation items per guidelines/Guidelines.md
export const BOTTOM_NAV_ITEMS: readonly BottomNavItem[] = [
  { icon: MapPin, label: 'Map', path: ROUTES.PARKING_MAP },
  { icon: CalendarDays, label: 'Sessions', path: ROUTES.SESSIONS },
  { icon: Bell, label: 'Alerts', path: ROUTES.NOTIFICATIONS },
  { icon: User, label: 'Profile', path: ROUTES.PROFILE },
];
