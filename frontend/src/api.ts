// Small API client: same-origin fetch, typed JSON, explicit HTTP errors.

import { setOnline } from './connectivity';
import { isUnreachable } from './reachability';

export { isUnreachable };

// The backend's session codes (backend/app/core/errors.py).
const SESSION_PROBLEM_CODES = ['session_required', 'password_change_required'];

const sessionProblemListeners = new Set<() => void>();

/** Calls `listener` for every response that reports a session problem. */
export function subscribeSessionProblems(listener: () => void) {
  sessionProblemListeners.add(listener);
  return () => {
    sessionProblemListeners.delete(listener);
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  // Raw response text, so `isServerUnreachable` can apply `isUnreachable`.
  readonly body: string;

  constructor(status: number, message: string, body = '', code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
    this.code = code;
  }
}

// True when the request never got a usable answer: fetch rejected (network
// failure) or a gateway answered without the backend's JSON error body.
export function isServerUnreachable(error: unknown): boolean {
  if (error instanceof ApiError) {
    return isUnreachable(error.status, error.body);
  }
  return error instanceof TypeError;
}

function detailFromBody(body: unknown): string | null {
  if (typeof body !== 'object' || body === null || !('detail' in body)) {
    return null;
  }
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) =>
        typeof item === 'object' && item !== null && 'msg' in item
          ? String((item as { msg: unknown }).msg)
          : 'Invalid input',
      )
      .join('; ');
  }
  return null;
}

function errorMessage(status: number, text: string): string {
  if (!text) return `Request failed (${status})`;
  try {
    return detailFromBody(JSON.parse(text)) ?? text;
  } catch {
    return text;
  }
}

function codeFromBody(text: string): string | undefined {
  try {
    const body: unknown = JSON.parse(text);
    if (typeof body === 'object' && body !== null && 'code' in body) {
      const code = (body as { code: unknown }).code;
      if (typeof code === 'string') return code;
    }
  } catch {
    // Not JSON: no code.
  }
  return undefined;
}

export async function request<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch (error) {
    if (isServerUnreachable(error)) setOnline(false);
    throw error;
  }
  const text = await response.text();
  // Any answer except a bare gateway error proves the server is reachable.
  setOnline(!isUnreachable(response.status, text));
  if (!response.ok) {
    const code = codeFromBody(text);
    if (code !== undefined && SESSION_PROBLEM_CODES.includes(code)) {
      sessionProblemListeners.forEach((listener) => listener());
    }
    throw new ApiError(
      response.status,
      errorMessage(response.status, text),
      text,
      code,
    );
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return JSON.parse(text) as T;
}
