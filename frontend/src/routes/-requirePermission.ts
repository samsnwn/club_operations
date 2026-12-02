// Not a route: the `-` prefix keeps this file out of the generated route tree.

import { redirect } from '@tanstack/react-router';

import { can, type Permission } from '../auth';
import type { RouterContext } from '../router';

/** A `beforeLoad` that sends users without `action` to `/`. */
export function requirePermission(action: Permission) {
  return ({ context }: { context: RouterContext }) => {
    if (!can(context.user, action)) {
      throw redirect({ to: '/', replace: true });
    }
  };
}
