// Route screens. Each wraps an existing component with the session it needs;
// the route files in src/routes/ decide which one shows.

import {
  getRouteApi,
  Link,
  useLocation,
  useNavigate,
} from '@tanstack/react-router';
import { useEffect, useState } from 'react';

import { can } from './auth';
import { ChangePassword } from './ChangePassword';
// The extension keeps case-insensitive file systems from resolving dashboard.ts.
import { Dashboard } from './Dashboard.tsx';
import { EventDetail, LoadEvent } from './EventDetail';
import { EventForm } from './EventForm';
import { EventsOverview } from './EventsOverview';
import { InvoiceWorkspace } from './InvoiceWorkspace';
import { Login } from './Login';
import { useSession } from './session';
import { StaffPanel } from './StaffPanel';
import { Crest, Sign, Wordmark } from './ui/Brand';

export function LoginScreen() {
  const { notice, setUser } = useSession();
  // Once the user is set, the /login guard sends them on to the validated
  // ?redirect= target.
  return (
    <main className="auth-layout">
      <Login onLogin={setUser} />
      {notice && (
        <p className="alert alert-danger" role="alert">
          {notice}
        </p>
      )}
    </main>
  );
}

export function DashboardScreen() {
  const { user, onAuthProblem } = useSession();
  if (!user) return null;
  return (
    <Dashboard permissions={user.permissions} onAuthProblem={onAuthProblem} />
  );
}

export function InvoicesScreen() {
  const { onAuthProblem } = useSession();
  return <InvoiceWorkspace onAuthProblem={onAuthProblem} />;
}

export function StaffScreen() {
  const { user, onAuthProblem } = useSession();
  if (!user) return null;
  return <StaffPanel currentUser={user} onAuthProblem={onAuthProblem} />;
}

const eventsRoute = getRouteApi('/_authenticated/events/');
const eventRoute = getRouteApi('/_authenticated/events/$eventId/');
const editEventRoute = getRouteApi('/_authenticated/events/$eventId/edit');

export function EventsScreen() {
  const { user, onAuthProblem } = useSession();
  const { view, month } = eventsRoute.useSearch();
  return (
    <EventsOverview
      view={view}
      month={month}
      canEdit={can(user, 'events.edit')}
      onAuthProblem={onAuthProblem}
    />
  );
}

export function EventScreen() {
  const { user, onAuthProblem } = useSession();
  const { eventId } = eventRoute.useParams();
  const navigate = useNavigate();
  const passed = useLocation({ select: (location) => location.state.overlaps });
  // Overlaps from the save that led here. Browsers keep history state across
  // a reload, so it is cleared once read: a reload drops the warning.
  const [overlaps] = useState(() => passed ?? []);
  useEffect(() => {
    if (passed) {
      void navigate({
        to: '/events/$eventId',
        params: { eventId },
        replace: true,
        state: {},
      });
    }
  }, [passed, eventId, navigate]);

  return (
    <LoadEvent eventId={eventId} onAuthProblem={onAuthProblem}>
      {(event) => (
        <EventDetail
          event={event}
          canEdit={can(user, 'events.edit')}
          overlaps={overlaps}
        />
      )}
    </LoadEvent>
  );
}

export function NewEventScreen() {
  const { onAuthProblem } = useSession();
  return <EventForm onAuthProblem={onAuthProblem} />;
}

export function EditEventScreen() {
  const { onAuthProblem } = useSession();
  const { eventId } = editEventRoute.useParams();
  return (
    <LoadEvent eventId={eventId} onAuthProblem={onAuthProblem}>
      {(event) => (
        <EventForm key={event.id} event={event} onAuthProblem={onAuthProblem} />
      )}
    </LoadEvent>
  );
}

export function AccountScreen() {
  const { user } = useSession();
  return (
    <section className="empty-state" aria-label="Your account">
      {can(user, 'events.view') ? (
        <>
          <h2>Your account can see Events.</h2>
          <p>
            Open the Events tab for upcoming events and the calendar. Invoice
            review is limited to owners and administrators. You can change your
            password or sign out above.
          </p>
        </>
      ) : (
        <>
          <h2>No sections are assigned to your account yet.</h2>
          <p>
            Invoice review is limited to owners and administrators. You can
            change your password or sign out above.
          </p>
        </>
      )}
    </section>
  );
}

export function PasswordScreen() {
  const { user, setUser, signOut } = useSession();
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <ChangePassword
      user={user}
      onChanged={(next) => {
        setUser(next);
        void navigate({ to: '/' });
      }}
      onSignOut={signOut}
    />
  );
}

export function NotFoundScreen() {
  return (
    <main className="auth-layout">
      <section className="auth-stack" aria-label="Page not found">
        <Sign className="auth-sign">
          <Crest />
          <Wordmark className="auth-wordmark" />
          <span className="auth-tagline">Club operations</span>
        </Sign>
        <div className="card auth-card">
          <h1>Page not found</h1>
          <p className="auth-hint">This page doesn't exist.</p>
          <p>
            <Link to="/">Go to the start page</Link>
          </p>
        </div>
      </section>
    </main>
  );
}
