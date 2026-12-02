// What a reported session problem does to the signed-in user. Reports come from
// request() in api.ts through App. It has no dependencies, so Node can check
// it directly (see README).

/** True when the backend said there is no valid session. */
export function isSessionRequired(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'code' in error &&
    error.code === 'session_required'
  );
}

/**
 * Returns the report handler: it re-reads the session, one check at a time,
 * and clears the user only when the session is gone. A result is dropped when
 * the user changed while the check was running.
 */
export function createSessionCheck<User>(
  me: () => Promise<User>,
  currentUser: () => User | null,
  setUser: (user: User) => void,
  clearUser: () => void,
): () => Promise<void> {
  let running = false;

  return async () => {
    const checked = currentUser();
    if (running || checked === null) return;
    running = true;
    try {
      const user = await me();
      if (currentUser() === checked) setUser(user);
    } catch (error) {
      if (currentUser() === checked && isSessionRequired(error)) clearUser();
    } finally {
      running = false;
    }
  };
}
