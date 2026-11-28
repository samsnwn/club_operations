import { createFileRoute, redirect } from '@tanstack/react-router';

import { can } from '../../auth';
import { InvoicesScreen } from '../../screens';

// Users without `invoices.review` never render this screen, even by typed URL.
export const Route = createFileRoute('/_authenticated/invoices')({
  beforeLoad: ({ context }) => {
    if (!can(context.user, 'invoices.review')) {
      throw redirect({ to: '/', replace: true });
    }
  },
  staticData: {
    title: 'Invoice review',
    description:
      'Import captured invoices, check the suggestions, and confirm what is ready for export.',
  },
  component: InvoicesScreen,
});
