// Typed calls for the events API (`backend/app/api/v1/events.py`). Dates are
// club-local ISO dates and times "HH:MM:SS"; see eventDates.ts for display.

import { request } from './api';

export type EventStatus = 'draft' | 'confirmed' | 'cancelled';

export type Event = {
  id: number;
  name: string;
  date: string;
  start_time: string;
  end_time: string | null;
  end_date: string | null;
  status: EventStatus;
  expected_attendance: number | null;
  line_up: string | null;
  promoter_name: string | null;
  promoter_phone: string | null;
  promoter_email: string | null;
  description: string | null;
  internal_notes: string | null;
};

export type EventSaved = { event: Event; overlaps: Event[] };

/** Every field the API accepts; `id` and the derived `end_date` are not. */
export type EventFields = Omit<Event, 'id' | 'end_date'>;

export type NewEvent = Pick<EventFields, 'name' | 'date' | 'start_time'> &
  Partial<EventFields>;

/** Name, date, start time and status can be changed but not cleared. */
export type EventChanges = Partial<EventFields>;

export const STATUS_LABELS: Record<EventStatus, string> = {
  draft: 'Draft',
  confirmed: 'Confirmed',
  cancelled: 'Cancelled',
};

/** Maps event statuses onto the badge palette (docs/design-system.md). */
export function statusBadge(status: EventStatus): string {
  if (status === 'draft') return 'badge badge-info';
  if (status === 'confirmed') return 'badge badge-success';
  return 'badge';
}

export function listUpcomingEvents(): Promise<Event[]> {
  return request<Event[]>('/events/upcoming');
}

export function listEvents(from: string, to: string): Promise<Event[]> {
  const query = new URLSearchParams({ from, to });
  return request<Event[]>(`/events?${query}`);
}

export function getEvent(id: number): Promise<Event> {
  return request<Event>(`/events/${id}`);
}

export function createEvent(payload: NewEvent): Promise<EventSaved> {
  return request<EventSaved>('/events', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateEvent(
  id: number,
  changes: EventChanges,
): Promise<EventSaved> {
  return request<EventSaved>(`/events/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(changes),
  });
}
