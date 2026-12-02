import { createFileRoute, redirect } from '@tanstack/react-router';

import { can } from '../../../auth';
import { EventForm } from '../../../EventForm';

// Users without `events.edit` never render the form, even by typed URL.
export const Route = createFileRoute('/_authenticated/events/new')({
  beforeLoad: ({ context }) => {
    if (!can(context.user, 'events.edit')) {
      throw redirect({ to: '/', replace: true });
    }
  },
  staticData: {
    title: 'New event',
    description: 'Enter the date and times in club time.',
  },
  component: EventForm,
});
