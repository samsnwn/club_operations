import { createFileRoute, redirect } from '@tanstack/react-router';

import { can } from '../../auth';

// `/` has no screen of its own: it sends each user to their landing page.
export const Route = createFileRoute('/_authenticated/')({
  beforeLoad: ({ context }) => {
    throw redirect({
      to: can(context.user, 'invoices.review')
        ? '/invoices'
        : can(context.user, 'events.view')
          ? '/events'
          : '/account',
      replace: true,
    });
  },
});
