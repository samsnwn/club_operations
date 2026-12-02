// When a response means "the server can't be reached" (show the Offline bar)
// rather than "the server answered with a fault" (show the message inline).
// A gateway status counts only without a JSON `detail` body: Caddy's empty 502
// when the backend is down. The backend's own 502/503 for invoice-service
// faults always carry a `detail`. It has no dependencies, so Node can check it
// directly (see README).

const GATEWAY_STATUSES = [502, 503, 504];

export function isUnreachable(status: number, body: string): boolean {
  if (!GATEWAY_STATUSES.includes(status)) return false;
  try {
    const parsed: unknown = JSON.parse(body);
    return !(
      typeof parsed === 'object' &&
      parsed !== null &&
      !Array.isArray(parsed) &&
      'detail' in parsed
    );
  } catch {
    return true;
  }
}
