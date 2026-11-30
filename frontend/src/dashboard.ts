// The module dashboard on `/`: which boxes a user sees and what the Events box
// says. It imports nothing at runtime and uses only erasable syntax, so Node
// can check it directly (see README).

import type { Permission } from './auth';
import type { Event } from './events';

export type LiveBox = {
  key: 'events' | 'invoices' | 'staff' | 'account';
  title: string;
  description: string;
  path: '/events' | '/invoices' | '/staff' | '/account/password';
  /** Null when every signed-in user may open it. */
  permission: Permission | null;
};

export type ComingSoonBox = { title: string; description: string };

/** Live boxes in display order. */
export const LIVE_BOXES: readonly LiveBox[] = [
  {
    key: 'events',
    title: 'Events',
    description: 'Upcoming nights and the calendar.',
    path: '/events',
    permission: 'events.view',
  },
  {
    key: 'invoices',
    title: 'Invoices',
    description: 'Review imported invoices.',
    path: '/invoices',
    permission: 'invoices.review',
  },
  {
    key: 'staff',
    title: 'Staff accounts',
    description: 'Create accounts and manage access.',
    path: '/staff',
    permission: 'staff.manage',
  },
  {
    key: 'account',
    title: 'Account',
    description: 'Change your password.',
    path: '/account/password',
    permission: null,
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

/** The live boxes a user with `permissions` may open, in display order. */
export function liveBoxesFor(permissions: readonly Permission[]): LiveBox[] {
  return LIVE_BOXES.filter(
    (box) => box.permission === null || permissions.includes(box.permission),
  );
}

/**
 * The first not-cancelled event of the upcoming list (already in start order)
 * and how many not-cancelled events it holds.
 */
export function nextEvent<T extends Pick<Event, 'status'>>(
  upcoming: readonly T[],
): { next: T | null; count: number } {
  const live = upcoming.filter((event) => event.status !== 'cancelled');
  return { next: live[0] ?? null, count: live.length };
}
