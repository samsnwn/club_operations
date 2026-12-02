import { RouterProvider } from '@tanstack/react-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import './App.css';
import { isServerUnreachable, subscribeSessionProblems } from './api';
import { logout, me, type CurrentUser } from './auth';
import { router } from './router';
import { SessionContext } from './session';
import { createSessionCheck, isSessionRequired } from './sessionCheck';
import { OfflineScreen } from './ui/Offline';

function App() {
  const [user, setUserState] = useState<CurrentUser | null>(null);
  const [checking, setChecking] = useState(true);
  const [notice, setNotice] = useState('');
  const [unreachable, setUnreachable] = useState(false);
  const [signOutError, setSignOutError] = useState('');

  // The user as of now, ahead of React's next render. Every change goes
  // through setUser so a running session check sees it at once.
  const currentUser = useRef<CurrentUser | null>(null);

  const setUser = useCallback((next: CurrentUser | null) => {
    currentUser.current = next;
    setUserState(next);
    if (!next) setSignOutError('');
  }, []);

  const runSessionCheck = useCallback(
    (isActive: () => boolean) => {
      me()
        .then((current) => {
          if (isActive()) setUser(current);
        })
        .catch((caught: unknown) => {
          if (!isActive()) return;
          if (isServerUnreachable(caught)) {
            setUnreachable(true);
          } else if (!isSessionRequired(caught)) {
            setNotice('Unable to check the session. Please reload the page.');
          }
        })
        .finally(() => {
          if (isActive()) setChecking(false);
        });
    },
    [setUser],
  );

  useEffect(() => {
    let active = true;
    runSessionCheck(() => active);
    return () => {
      active = false;
    };
  }, [runSessionCheck]);

  const retrySessionCheck = () => {
    setUnreachable(false);
    setChecking(true);
    runSessionCheck(() => true);
  };

  useEffect(() => {
    const clearUser = () => setUser(null);
    const recheck = createSessionCheck(
      me,
      () => currentUser.current,
      setUser,
      clearUser,
    );
    return subscribeSessionProblems(() => void recheck());
  }, [setUser]);

  // Sign-out goes to a plain /login; any other loss of the user lets the
  // guards send the browser to /login?redirect=<current page>.
  const signingOut = useRef(false);

  const signOut = useCallback(async () => {
    setSignOutError('');
    try {
      await logout();
    } catch {
      // The cookie may survive, so the user stays signed in.
      if (currentUser.current) {
        setSignOutError(
          "Couldn't sign out — check your connection and try again.",
        );
      }
      return;
    }
    setNotice('');
    // Already cleared (double click, lost session): no user change would
    // follow to reset the flag.
    if (!currentUser.current) return;
    signingOut.current = true;
    setUser(null);
  }, [setUser]);

  // The router only runs once the session check is done, so its guards never
  // see a user who is still being checked.
  const routed = !checking && !(!user && unreachable);

  // Re-run the route guards whenever the user changes (sign-in, sign-out,
  // expired session, password change).
  useEffect(() => {
    if (!routed) return;
    if (signingOut.current) {
      signingOut.current = false;
      void router.navigate({ to: '/login' });
    } else {
      void router.invalidate();
    }
  }, [user, routed]);

  const session = useMemo(
    () => ({
      user,
      notice,
      setUser,
      signOutError,
      signOut: () => void signOut(),
    }),
    [user, notice, setUser, signOutError, signOut],
  );

  if (checking) {
    return (
      <main className="auth-layout">
        <p className="status" role="status">
          Checking session…
        </p>
      </main>
    );
  }

  if (!routed) {
    return (
      <main className="auth-layout">
        <OfflineScreen onRetry={retrySessionCheck} />
      </main>
    );
  }

  return (
    <SessionContext value={session}>
      <RouterProvider router={router} context={{ user }} />
    </SessionContext>
  );
}

export default App;
