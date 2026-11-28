import { Link, useNavigate } from '@tanstack/react-router';
import { type FormEvent, useState } from 'react';

import { ApiError } from './api';
import {
  formatShortDate,
  formatTime,
  nextDay,
  parseIsoDate,
} from './eventDates';
import {
  createEvent,
  STATUS_LABELS,
  updateEvent,
  type Event,
  type EventChanges,
  type EventFields,
  type EventStatus,
  type NewEvent,
} from './events';

// Every input holds a string; `toFields` turns them back into API values.
type Values = Record<keyof EventFields, string>;

const EMPTY: Values = {
  name: '',
  date: '',
  start_time: '',
  end_time: '',
  status: 'draft',
  expected_attendance: '',
  line_up: '',
  promoter_name: '',
  promoter_phone: '',
  promoter_email: '',
  description: '',
  internal_notes: '',
};

const STATUSES: EventStatus[] = ['draft', 'confirmed', 'cancelled'];

function toValues(event: Event): Values {
  return {
    name: event.name,
    date: event.date,
    start_time: formatTime(event.start_time),
    end_time: event.end_time ? formatTime(event.end_time) : '',
    status: event.status,
    expected_attendance:
      event.expected_attendance === null
        ? ''
        : String(event.expected_attendance),
    line_up: event.line_up ?? '',
    promoter_name: event.promoter_name ?? '',
    promoter_phone: event.promoter_phone ?? '',
    promoter_email: event.promoter_email ?? '',
    description: event.description ?? '',
    internal_notes: event.internal_notes ?? '',
  };
}

/** API values for `keys`; a blank optional field becomes null. */
function toFields(values: Values, keys: (keyof Values)[]): EventChanges {
  const fields: Record<string, string | number | null> = {};
  for (const key of keys) {
    const value = values[key];
    if (value === '') fields[key] = null;
    else if (key === 'expected_attendance') fields[key] = Number(value);
    else if (key === 'start_time' || key === 'end_time') {
      fields[key] = formatTime(value);
    } else fields[key] = value;
  }
  return fields as EventChanges;
}

type Props = {
  /** The event being edited; a new event without it. */
  event?: Event;
  onAuthProblem: () => void;
};

/** Create and edit form for one event. */
export function EventForm({ event, onAuthProblem }: Props) {
  const navigate = useNavigate();
  const initial = event ? toValues(event) : EMPTY;
  const [values, setValues] = useState<Values>(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const set = (key: keyof Values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }));

  const keys = Object.keys(EMPTY) as (keyof Values)[];
  const endsNextDay =
    values.end_time !== '' &&
    values.start_time !== '' &&
    values.end_time < values.start_time &&
    parseIsoDate(values.date) !== null;

  const submit = async (submitted: FormEvent<HTMLFormElement>) => {
    submitted.preventDefault();
    setSaving(true);
    setError('');
    try {
      const saved = event
        ? await updateEvent(
            event.id,
            toFields(
              values,
              keys.filter((key) => values[key] !== initial[key]),
            ),
          )
        : await createEvent(
            toFields(
              values,
              keys.filter((key) => values[key] !== ''),
            ) as NewEvent,
          );
      await navigate({
        to: '/events/$eventId',
        params: { eventId: String(saved.event.id) },
        state: { overlaps: saved.overlaps },
      });
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        onAuthProblem();
        return;
      }
      setError(caught instanceof Error ? caught.message : 'Unable to save');
      setSaving(false);
    }
  };

  return (
    <form className="card event-form" onSubmit={submit}>
      <label className="field">
        Name
        <input
          className="input"
          value={values.name}
          onChange={(change) => set('name')(change.target.value)}
          required
        />
      </label>
      <label className="field">
        Date
        <input
          className="input"
          type="date"
          value={values.date}
          onChange={(change) => set('date')(change.target.value)}
          required
        />
      </label>
      <div className="event-times">
        <label className="field">
          Start
          <input
            className="input"
            type="time"
            value={values.start_time}
            onChange={(change) => set('start_time')(change.target.value)}
            required
          />
        </label>
        <label className="field">
          End
          <input
            className="input"
            type="time"
            value={values.end_time}
            onChange={(change) => set('end_time')(change.target.value)}
          />
        </label>
        {endsNextDay && (
          <p className="field-hint event-times-hint">
            → ends {formatShortDate(nextDay(values.date))}
          </p>
        )}
      </div>
      <label className="field">
        Status
        <select
          className="input"
          value={values.status}
          onChange={(change) => set('status')(change.target.value)}
        >
          {STATUSES.map((status) => (
            <option key={status} value={status}>
              {STATUS_LABELS[status]}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Expected attendance
        <input
          className="input"
          type="number"
          min={0}
          value={values.expected_attendance}
          onChange={(change) => set('expected_attendance')(change.target.value)}
        />
      </label>
      <label className="field">
        Line-up
        <textarea
          className="input"
          value={values.line_up}
          onChange={(change) => set('line_up')(change.target.value)}
        />
      </label>
      <fieldset className="event-fieldset">
        <legend>Promoter</legend>
        <label className="field">
          Name
          <input
            className="input"
            value={values.promoter_name}
            onChange={(change) => set('promoter_name')(change.target.value)}
          />
        </label>
        <label className="field">
          Phone
          <input
            className="input"
            type="tel"
            value={values.promoter_phone}
            onChange={(change) => set('promoter_phone')(change.target.value)}
          />
        </label>
        <label className="field">
          Email
          <input
            className="input"
            type="email"
            value={values.promoter_email}
            onChange={(change) => set('promoter_email')(change.target.value)}
          />
        </label>
      </fieldset>
      <label className="field">
        Description
        <textarea
          className="input"
          value={values.description}
          onChange={(change) => set('description')(change.target.value)}
        />
      </label>
      <label className="field">
        Internal notes
        <textarea
          className="input"
          value={values.internal_notes}
          onChange={(change) => set('internal_notes')(change.target.value)}
        />
      </label>

      {error && (
        <p className="alert alert-danger" role="alert">
          {error}
        </p>
      )}

      <div className="event-actions">
        {event ? (
          <Link
            to="/events/$eventId"
            params={{ eventId: String(event.id) }}
            className="btn btn-ghost"
          >
            Back
          </Link>
        ) : (
          <Link to="/events" className="btn btn-ghost">
            Back
          </Link>
        )}
        <button
          type="submit"
          className="btn btn-primary"
          disabled={saving}
          aria-busy={saving}
        >
          {event ? 'Save changes' : 'Create event'}
        </button>
      </div>
    </form>
  );
}
