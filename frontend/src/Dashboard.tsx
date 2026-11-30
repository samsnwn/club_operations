import { Link } from '@tanstack/react-router';

import type { Permission } from './auth';
import { COMING_SOON_BOXES, liveBoxesFor, nextEvent } from './dashboard';
import { formatDate, formatTimeRange } from './eventDates';
import { listUpcomingEvents } from './events';
import { useEvents } from './EventsOverview';

type Props = {
  permissions: readonly Permission[];
  onAuthProblem: () => void;
};

/** The `/` launcher: the user's live modules, then the planned ones. */
export function Dashboard({ permissions, onAuthProblem }: Props) {
  return (
    <ul
      aria-label="Modules"
      className="m-0 grid list-none grid-cols-2 gap-3 p-0 wrap-anywhere sm:grid-cols-3 sm:gap-4 lg:grid-cols-4"
    >
      {liveBoxesFor(permissions).map((box) => (
        <li
          key={box.key}
          className={
            box.key === 'events' ? 'lg:col-span-2 lg:row-span-2' : undefined
          }
        >
          <Link
            to={box.path}
            className="card card-interactive flex h-full flex-col gap-2 p-4 text-fg no-underline sm:p-6"
          >
            <h2 className="text-lg">{box.title}</h2>
            <span className="text-sm text-fg-muted">{box.description}</span>
            {box.key === 'events' && (
              <NextEvent onAuthProblem={onAuthProblem} />
            )}
          </Link>
        </li>
      ))}
      {COMING_SOON_BOXES.map((box) => (
        <li key={box.title}>
          <div className="card flex h-full flex-col items-start gap-2 bg-surface-sunken p-4 text-fg-subtle shadow-none sm:p-6">
            <h2 className="text-lg text-fg-muted">{box.title}</h2>
            <span className="badge">Coming soon</span>
            <span className="text-sm">{box.description}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** The Events box's next night and upcoming count. */
function NextEvent({ onAuthProblem }: { onAuthProblem: () => void }) {
  const result = useEvents('upcoming', listUpcomingEvents, onAuthProblem);

  if (result === null) {
    return (
      <span className="mt-auto block min-h-30 pt-2 text-sm text-fg-subtle sm:min-h-25">
        Loading…
      </span>
    );
  }
  if (typeof result === 'string') {
    return (
      <span className="mt-auto pt-2 text-sm text-fg-muted">
        Couldn't load the next event
      </span>
    );
  }

  const { next, count } = nextEvent(result);
  if (!next) {
    return (
      <span className="mt-auto pt-2 text-sm text-fg-muted">
        No upcoming events
      </span>
    );
  }

  return (
    <span className="mt-auto grid gap-1 pt-2">
      <span className="text-sm text-fg-muted lg:text-xl">
        Next: {formatDate(next.date)} ·{' '}
        {formatTimeRange(next.start_time, next.end_time)}
      </span>
      <strong className="text-heading lg:text-3xl">{next.name}</strong>
      <span className="text-sm text-fg-muted">{count} upcoming</span>
    </span>
  );
}
