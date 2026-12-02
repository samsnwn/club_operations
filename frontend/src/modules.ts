// The modules behind the nav tabs and the dashboard boxes: where each one lives
// and which permission opens it. It imports nothing at runtime and uses only
// erasable syntax, so Node can check it directly (see README).

import type { Permission } from './auth';

export type Module = {
  key: 'events' | 'invoices' | 'staff' | 'account';
  path: '/events' | '/invoices' | '/staff' | '/account/password';
  /** Null when every signed-in user may open it. */
  permission: Permission | null;
  tabLabel: string;
  boxTitle: string;
  boxDescription: string;
};

export type ComingSoonBox = { title: string; description: string };

/** Modules in display order. */
const MODULES: readonly Module[] = [
  {
    key: 'events',
    path: '/events',
    permission: 'events.view',
    tabLabel: 'Events',
    boxTitle: 'Events',
    boxDescription: 'Upcoming nights and the calendar.',
  },
  {
    key: 'invoices',
    path: '/invoices',
    permission: 'invoices.review',
    tabLabel: 'Invoices',
    boxTitle: 'Invoices',
    boxDescription: 'Review imported invoices.',
  },
  {
    key: 'staff',
    path: '/staff',
    permission: 'staff.manage',
    tabLabel: 'Staff',
    boxTitle: 'Staff accounts',
    boxDescription: 'Create accounts and manage access.',
  },
  {
    key: 'account',
    path: '/account/password',
    permission: null,
    tabLabel: 'Password',
    boxTitle: 'Account',
    boxDescription: 'Change your password.',
  },
];

/** Modules that are planned but not built, shown greyed out to everyone. */
export const COMING_SOON_BOXES: readonly ComingSoonBox[] = [
  {
    title: 'Promoter submissions',
    description: 'Review proposals sent through private links.',
  },
  { title: 'Shifts', description: 'Rotas and event assignments.' },
  { title: 'Stock', description: 'Counts, shortages and orders.' },
  {
    title: 'Documents',
    description: 'Riders, manuals and technical information.',
  },
];

/** The modules a user with `permissions` may open, in display order. */
export function modulesFor(permissions: readonly Permission[]): Module[] {
  return MODULES.filter(
    ({ permission }) => permission === null || permissions.includes(permission),
  );
}
