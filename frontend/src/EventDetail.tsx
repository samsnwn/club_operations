import { Link } from '@tanstack/react-router';
import { type ReactNode, useEffect, useState } from 'react';

import { ApiError } from './api';
import { formatDate, formatShortDate, formatTimeRange } from './eventDates';
import {
  getEvent,
  STATUS_LABELS,
  statusBadge,
  type Event,
  type EventStatus,
} from './events';

export function EventStatusBadge({ status }: { status: EventStatus }) {
  return <span className={statusBadge(status)}>{STATUS_LABELS[status]}</span>;
}

export function EventNotFound() {
  return (
    <section className="empty-state" aria-label="Event not found">
      <h2>Event not found</h2>
      <p>
        <Link to="/events">Back to events</Link>
      </p>
    </section>
  );
}

type Loaded =
  | { id: string; event: Event }
  | { id: string; missing: true }
  | { id: string; error: string };

/**
 * Loads the event for a `$eventId` param and renders `children` with it, or
 * the not-found state (404 or a non-numeric id) or the API error.
 */
export function LoadEvent({
  eventId,
  onAuthProblem,
  children,
}: {
  eventId: string;
  onAuthProblem: () => void;
  children: (event: Event) => ReactNode;
}) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const valid = /^\d+$/.test(eventId);

  useEffect(() => {
    if (!valid) return;
    let current = true;
    getEvent(Number(eventId)).then(
      (event) => {
        if (current) setLoaded({ id: eventId, event });
      },
      (caught: unknown) => {
        if (!current) return;
        if (caught instanceof ApiError && caught.status === 401) {
          onAuthProblem();
          return;
        }
        if (caught instanceof ApiError && caught.status === 404) {
          setLoaded({ id: eventId, missing: true });
          return;
        }
        setLoaded({
          id: eventId,
          error:
            caught instanceof Error ? caught.message : 'Unable to load event',
        });
      },
    );
    return () => {
      current = false;
    };
  }, [eventId, valid, onAuthProblem]);

  if (!valid) return <EventNotFound />;
  if (!loaded || loaded.id !== eventId) {
    return <p className="status">Loading event…</p>;
  }
  if ('missing' in loaded) return <EventNotFound />;
  if ('error' in loaded) {
    return (
      <p className="alert alert-danger" role="alert">
        {loaded.error}
      </p>
    );
  }
  return children(loaded.event);
}

const DETAIL_FIELDS: [keyof Event, string][] = [
  ['expected_attendance', 'Expected attendance'],
  ['line_up', 'Line-up'],
  ['promoter_name', 'Promoter name'],
  ['promoter_phone', 'Promoter phone'],
  ['promoter_email', 'Promoter email'],
  ['description', 'Description'],
  ['internal_notes', 'Internal notes'],
];

function fieldValue(event: Event, field: keyof Event): ReactNode {
  const value = String(event[field]);
  if (field === 'promoter_email') {
    return <a href={`mailto:${value}`}>{value}</a>;
  }
  if (field === 'promoter_phone') {
    return <a href={`tel:${value.replace(/\s/g, '')}`}>{value}</a>;
  }
  return value;
}

type DetailProps = {
  event: Event;
  canEdit: boolean;
  /** Overlaps reported by the save that led here, if any. */
  overlaps: Event[];
};

export function EventDetail({ event, canEdit, overlaps }: DetailProps) {
  const filled = DETAIL_FIELDS.filter(([field]) => {
    const value = event[field];
    return value !== null && value !== '';
  });

  return (
    <article
      className={`card event-detail${
        event.status === 'cancelled' ? ' event-muted' : ''
      }`}
    >
      {overlaps.length > 0 && (
        <p className="alert alert-warning" role="status">
          Saved. This overlaps with:{' '}
          {overlaps
            .map((other) => `${other.name} (${formatDate(other.date)})`)
            .join(', ')}
        </p>
      )}

      <header className="event-detail-header">
        <h2>{event.name}</h2>
        <EventStatusBadge status={event.status} />
      </header>
      <p className="event-when">
        <span>{formatDate(event.date)}</span>
        <span>{formatTimeRange(event.start_time, event.end_time)}</span>
        {event.end_date && event.end_date !== event.date && (
          <span>ends {formatShortDate(event.end_date)}</span>
        )}
      </p>

      {filled.length > 0 && (
        <dl className="event-fields">
          {filled.map(([field, label]) => (
            <div key={field}>
              <dt>{label}</dt>
              <dd>{fieldValue(event, field)}</dd>
            </div>
          ))}
        </dl>
      )}

      <div className="event-actions">
        <Link to="/events" className="btn btn-ghost">
          Back to events
        </Link>
        {canEdit && (
          <Link
            to="/events/$eventId/edit"
            params={{ eventId: String(event.id) }}
            className="btn btn-primary"
          >
            Edit
          </Link>
        )}
      </div>
    </article>
  );
}
