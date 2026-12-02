import { type FormEvent, useState } from 'react';

import { ApiError } from './api';
import { changePassword, type CurrentUser } from './auth';

type Props = {
  user: CurrentUser;
  forced?: boolean;
  /** Shown on the forced screen, which has the Sign out button. */
  signOutError?: string;
  onChanged: (user: CurrentUser) => void;
  onSignOut: () => void;
};

export function ChangePassword({
  user,
  forced = false,
  signOutError,
  onChanged,
  onSignOut,
}: Props) {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [repeatPassword, setRepeatPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (newPassword !== repeatPassword) {
      setError('The new passwords do not match');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await changePassword(currentPassword, newPassword);
      setDone(true);
      onChanged({ ...user, must_change_password: false });
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : 'Unable to change the password',
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      className={`card auth-card ${forced ? '' : 'auth-card-inline'}`}
      aria-label="Change password"
    >
      {forced && <p className="eyebrow">Blue Velvet · First sign-in</p>}
      {forced && <h1>Choose a new password</h1>}
      <p className="auth-hint">
        {forced
          ? 'Your account was created with a temporary password. Choose your own before continuing.'
          : `Signed in as ${user.username}. Other devices will be signed out.`}
      </p>
      <form className="auth-form" onSubmit={(event) => void submit(event)}>
        <label className="field">
          Current password
          <input
            className="input"
            type="password"
            autoComplete="current-password"
            required
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
          />
        </label>
        <label className="field">
          New password
          <input
            className="input"
            type="password"
            autoComplete="new-password"
            minLength={12}
            required
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
          />
        </label>
        <label className="field">
          Repeat new password
          <input
            className="input"
            type="password"
            autoComplete="new-password"
            minLength={12}
            required
            value={repeatPassword}
            onChange={(event) => setRepeatPassword(event.target.value)}
          />
        </label>
        <p className="field-hint">At least 12 characters.</p>
        <button
          type="submit"
          className="btn btn-primary"
          disabled={busy || done}
          aria-busy={busy}
        >
          {busy ? 'Saving…' : done ? 'Password changed' : 'Change password'}
        </button>
        {forced && (
          <button type="button" className="btn btn-ghost" onClick={onSignOut}>
            Sign out
          </button>
        )}
      </form>
      {error && (
        <p className="alert alert-danger form-error" role="alert">
          {error}
        </p>
      )}
      {signOutError && (
        <p className="alert alert-danger form-error" role="alert">
          {signOutError}
        </p>
      )}
    </section>
  );
}
