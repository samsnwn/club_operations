import { createFileRoute, redirect } from '@tanstack/react-router';

import { can } from '../../../../auth';
import { EditEventScreen } from '../../../../screens';

// Users without `events.edit` never render the form, even by typed URL.
export const Route = createFileRoute('/_authenticated/events/$eventId/edit')({
  beforeLoad: ({ context }) => {
    if (!can(context.user, 'events.edit')) {
      throw redirect({ to: '/', replace: true });
    }
  },
  staticData: {
    title: 'Edit event',
    description: 'Enter the date and times in club time.',
  },
  component: EditEventScreen,
});
