// What the Events box on the module dashboard says. It imports nothing at
// runtime and uses only erasable syntax, so Node can check it directly (see
// README).

import type { Event } from './events';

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
