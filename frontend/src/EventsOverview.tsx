import { Link } from '@tanstack/react-router';
import { useCallback, useEffect, useState } from 'react';

import { ApiError } from './api';
import {
  formatDate,
  formatMonth,
  formatTimeRange,
  monthBounds,
  monthGrid,
  monthOf,
  stepMonth,
  todayIso,
  WEEKDAY_NAMES,
} from './eventDates';
import {
  listEvents,
  listUpcomingEvents,
  STATUS_LABELS,
  type Event,
} from './events';
import { EventStatusBadge } from './EventDetail';

type View = 'list' | 'month';

type Props = {
  view: View;
  month: string;
  canEdit: boolean;
  onAuthProblem: () => void;
};

type Loaded = { key: string; events: Event[] } | { key: string; error: string };

// Shared with the dashboard's Events box. Exporting a hook from a component
// file makes edits here reload instead of hot-swapping, which is fine.
/** Loads events tagged with `key`; answers for an older key are dropped. */
// eslint-disable-next-line react-refresh/only-export-components
export function useEvents(
  key: string,
  load: () => Promise<Event[]>,
  onAuthProblem: () => void,
): Event[] | string | null {
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    let current = true;
    load().then(
      (events) => {
        if (current) setLoaded({ key, events });
      },
      (caught: unknown) => {
        if (!current) return;
        if (caught instanceof ApiError && caught.status === 401) {
          onAuthProblem();
          return;
        }
        setLoaded({
          key,
          error:
            caught instanceof Error ? caught.message : 'Unable to load events',
        });
      },
    );
    return () => {
      current = false;
    };
  }, [key, load, onAuthProblem]);

  if (!loaded || loaded.key !== key) return null;
  return 'events' in loaded ? loaded.events : loaded.error;
}

/** The `/events` page: the upcoming list or the month view. */
export function EventsOverview({ view, month, canEdit, onAuthProblem }: Props) {
  return (
    <section aria-label="Events">
      <div className="events-toolbar">
        <div className="events-views" aria-label="View">
          <ViewLink view="list" month={month} current={view} label="List" />
          <ViewLink view="month" month={month} current={view} label="Month" />
        </div>
        {canEdit && (
          <Link to="/events/new" className="btn btn-primary">
            New event
          </Link>
        )}
      </div>

      {view === 'month' ? (
        <MonthView month={month} onAuthProblem={onAuthProblem} />
      ) : (
        <UpcomingList onAuthProblem={onAuthProblem} />
      )}
    </section>
  );
}

function ViewLink({
  view,
  month,
  current,
  label,
}: {
  view: View;
  month: string;
  current: View;
  label: string;
}) {
  // Link itself marks the one matching the current search aria-current="page".
  return (
    <Link
      to="/events"
      search={{ view, month }}
      className={`btn btn-sm ${view === current ? 'btn-secondary' : 'btn-ghost'}`}
    >
      {label}
    </Link>
  );
}

function UpcomingList({ onAuthProblem }: { onAuthProblem: () => void }) {
  const result = useEvents('upcoming', listUpcomingEvents, onAuthProblem);

  if (result === null) return <p className="status">Loading events…</p>;
  if (typeof result === 'string') {
    return (
      <p className="alert alert-danger" role="alert">
        {result}
      </p>
    );
  }
  if (result.length === 0) {
    return (
      <section className="empty-state" aria-label="Upcoming events">
        <h2>No upcoming events.</h2>
      </section>
    );
  }

  return (
    <ul className="event-list">
      {result.map((event) => (
        <li key={event.id}>
          <Link
            to="/events/$eventId"
            params={{ eventId: String(event.id) }}
            className={`card card-interactive event-card${
              event.status === 'cancelled' ? ' event-muted' : ''
            }`}
          >
            <span className="event-summary">
              <strong>{event.name}</strong>
              <span className="text-muted">
                {formatDate(event.date)} ·{' '}
                {formatTimeRange(event.start_time, event.end_time)}
              </span>
            </span>
            <EventStatusBadge status={event.status} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function MonthView({
  month,
  onAuthProblem,
}: {
  month: string;
  onAuthProblem: () => void;
}) {
  const { first, last } = monthBounds(month);
  const load = useCallback(() => listEvents(first, last), [first, last]);
  const result = useEvents(month, load, onAuthProblem);
  const today = todayIso();
  const events = Array.isArray(result) ? result : [];

  return (
    <div className="month">
      <div className="month-controls">
        <h2>{formatMonth(month)}</h2>
        <div className="month-steps">
          <Link
            to="/events"
            search={{ view: 'month', month: stepMonth(month, -1) }}
            className="btn btn-ghost btn-sm"
            aria-label="Previous month"
          >
            ‹ Previous
          </Link>
          <Link
            to="/events"
            search={{ view: 'month', month: monthOf(today) }}
            className="btn btn-secondary btn-sm"
          >
            Today
          </Link>
          <Link
            to="/events"
            search={{ view: 'month', month: stepMonth(month, 1) }}
            className="btn btn-ghost btn-sm"
            aria-label="Next month"
          >
            Next ›
          </Link>
        </div>
      </div>

      {typeof result === 'string' && (
        <p className="alert alert-danger" role="alert">
          {result}
        </p>
      )}
      {Array.isArray(result) && result.length === 0 && (
        <p className="status">No events this month.</p>
      )}

      <div className="month-grid" role="grid" aria-label={formatMonth(month)}>
        <div className="month-row" role="row">
          {WEEKDAY_NAMES.map((name) => (
            <span key={name} className="month-weekday" role="columnheader">
              {name}
            </span>
          ))}
        </div>
        {monthGrid(month).map((week) => (
          <div key={week[0].iso} className="month-row" role="row">
            {week.map((day) => (
              <div
                key={day.iso}
                role="gridcell"
                className={`month-day${day.inMonth ? '' : ' month-day-outside'}`}
                aria-current={day.iso === today ? 'date' : undefined}
              >
                <span className="month-day-number">{day.day}</span>
                {day.inMonth &&
                  events
                    .filter((event) => event.date === day.iso)
                    .map((event) => (
                      <Link
                        key={event.id}
                        to="/events/$eventId"
                        params={{ eventId: String(event.id) }}
                        className="month-event"
                        data-status={event.status}
                        title={`${event.name} · ${STATUS_LABELS[event.status]}`}
                      >
                        {event.name}
                        <span className="month-event-status max-md:sr-only">
                          {' '}
                          · {STATUS_LABELS[event.status]}
                        </span>
                      </Link>
                    ))}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
