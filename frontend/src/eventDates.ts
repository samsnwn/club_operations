// Calendar-date helpers for the events screens. Event dates are club-local
// calendar dates ("2026-12-12"), never instants, so nothing here goes through
// the browser's time zone: day arithmetic uses Date.UTC and UTC getters only.
// It imports nothing and uses only erasable syntax, so Node can check it
// directly (see README).

export type CalendarDate = { year: number; month: number; day: number };

export type GridDay = { iso: string; day: number; inMonth: boolean };

// Fixed English short names: Intl renders September as "Sept" on some ICUs.
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

export const WEEKDAY_NAMES: readonly string[] = WEEKDAYS;

const DAY_MS = 86_400_000;

function pad(value: number, width = 2): string {
  return String(value).padStart(width, '0');
}

function dayNumber(date: CalendarDate): number {
  return Date.UTC(date.year, date.month - 1, date.day) / DAY_MS;
}

function fromDayNumber(value: number): CalendarDate {
  const utc = new Date(value * DAY_MS);
  return {
    year: utc.getUTCFullYear(),
    month: utc.getUTCMonth() + 1,
    day: utc.getUTCDate(),
  };
}

/** `YYYY-MM-DD` as a calendar date, or null when it is not a real date. */
export function parseIsoDate(value: string): CalendarDate | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  const date = {
    year: Number(match[1]),
    month: Number(match[2]),
    day: Number(match[3]),
  };
  return toIsoDate(fromDayNumber(dayNumber(date))) === value ? date : null;
}

export function toIsoDate(date: CalendarDate): string {
  return `${pad(date.year, 4)}-${pad(date.month)}-${pad(date.day)}`;
}

/** Monday is 0, Sunday is 6. */
function weekday(date: CalendarDate): number {
  return (new Date(dayNumber(date) * DAY_MS).getUTCDay() + 6) % 7;
}

function requireDate(iso: string): CalendarDate {
  const date = parseIsoDate(iso);
  if (!date) throw new Error(`Invalid date: ${iso}`);
  return date;
}

/** "Fri 12 Dec 2026". */
export function formatDate(iso: string): string {
  const date = requireDate(iso);
  return `${formatShortDate(iso)} ${date.year}`;
}

/** "Sat 13 Dec" (no year), used for a next-day end. */
export function formatShortDate(iso: string): string {
  const date = requireDate(iso);
  return `${WEEKDAYS[weekday(date)]} ${date.day} ${MONTHS[date.month - 1]}`;
}

/** "HH:MM[:SS]" as "HH:MM". */
export function formatTime(time: string): string {
  return time.slice(0, 5);
}

/** "23:00 – 05:00", or "from 23:00" without an end. */
export function formatTimeRange(start: string, end: string | null): string {
  if (!end) return `from ${formatTime(start)}`;
  return `${formatTime(start)} – ${formatTime(end)}`;
}

/** The ISO date one day after `iso`, across month and year ends. */
export function nextDay(iso: string): string {
  return toIsoDate(fromDayNumber(dayNumber(requireDate(iso)) + 1));
}

/** A valid `YYYY-MM` (month 01 to 12), or null. */
export function parseMonth(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  const match = /^(\d{4})-(\d{2})$/.exec(value);
  if (!match) return null;
  const month = Number(match[2]);
  return month >= 1 && month <= 12 ? value : null;
}

function splitMonth(month: string): { year: number; month: number } {
  if (!parseMonth(month)) throw new Error(`Invalid month: ${month}`);
  return { year: Number(month.slice(0, 4)), month: Number(month.slice(5)) };
}

/** The month `delta` months from `month`, across year boundaries. */
export function stepMonth(month: string, delta: number): string {
  const parts = splitMonth(month);
  const index = parts.year * 12 + (parts.month - 1) + delta;
  return `${pad(Math.floor(index / 12), 4)}-${pad((index % 12) + 1)}`;
}

/** First and last day of `month` as ISO dates. */
export function monthBounds(month: string): { first: string; last: string } {
  const parts = splitMonth(month);
  const first = { year: parts.year, month: parts.month, day: 1 };
  const next = splitMonth(stepMonth(month, 1));
  const last = fromDayNumber(
    dayNumber({ year: next.year, month: next.month, day: 1 }) - 1,
  );
  return { first: toIsoDate(first), last: toIsoDate(last) };
}

/** Whole Monday-first weeks covering `month`. */
export function monthGrid(month: string): GridDay[][] {
  const bounds = monthBounds(month);
  const first = requireDate(bounds.first);
  const start = dayNumber(first) - weekday(first);
  const end = dayNumber(requireDate(bounds.last));
  const weeks: GridDay[][] = [];
  for (let day = start; day <= end; day += 7) {
    const week: GridDay[] = [];
    for (let offset = 0; offset < 7; offset += 1) {
      const date = fromDayNumber(day + offset);
      week.push({
        iso: toIsoDate(date),
        day: date.day,
        inMonth: date.year === first.year && date.month === first.month,
      });
    }
    weeks.push(week);
  }
  return weeks;
}

/** The month heading, "Dec 2026". */
export function formatMonth(month: string): string {
  const parts = splitMonth(month);
  return `${MONTHS[parts.month - 1]} ${parts.year}`;
}

/** The browser's local calendar date, which is the club's for its staff. */
export function todayIso(now: Date = new Date()): string {
  return toIsoDate({
    year: now.getFullYear(),
    month: now.getMonth() + 1,
    day: now.getDate(),
  });
}

/** The month containing `iso`. */
export function monthOf(iso: string): string {
  return iso.slice(0, 7);
}
