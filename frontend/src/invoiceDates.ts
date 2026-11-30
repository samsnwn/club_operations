// Invoice dates on the review screen: the API speaks ISO `YYYY-MM-DD`, the
// reviewer reads and types German `DD.MM.YY`. Invoice dates are calendar
// dates, never instants, so validation goes through Date.UTC and never the
// browser's time zone. It imports nothing and uses only erasable syntax, so
// Node can check it directly (see README).

function pad(value: number, width = 2): string {
  return String(value).padStart(width, '0');
}

/** The ISO date for year/month/day, or null when it is not a real date. */
function isoDate(year: number, month: number, day: number): string | null {
  const utc = new Date(Date.UTC(year, month - 1, day));
  if (
    utc.getUTCFullYear() !== year ||
    utc.getUTCMonth() !== month - 1 ||
    utc.getUTCDate() !== day
  ) {
    return null;
  }
  return `${pad(year, 4)}-${pad(month)}-${pad(day)}`;
}

/** A real `YYYY-MM-DD` as "DD.MM.YY" ("2026-11-04" → "04.11.26"), or null. */
export function formatInvoiceDate(iso: string): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return null;
  const [year, month, day] = match.slice(1).map(Number);
  if (isoDate(year, month, day) !== iso) return null;
  return `${match[3]}.${match[2]}.${match[1].slice(2)}`;
}

/** "D.M.YY" or "D.M.YYYY" (YY means 20YY, optional spaces after the dots)
 * as an ISO date, or null when it is anything else or not a real date. */
export function parseInvoiceDate(text: string): string | null {
  const match = /^(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{2}|\d{4})$/.exec(text.trim());
  if (!match) return null;
  const year = Number(match[3].length === 2 ? `20${match[3]}` : match[3]);
  return isoDate(year, Number(match[2]), Number(match[1]));
}
