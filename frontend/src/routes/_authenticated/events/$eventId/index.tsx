import { createFileRoute, redirect } from '@tanstack/react-router';

import { can } from '../../../../auth';
import { EventScreen } from '../../../../screens';

export const Route = createFileRoute('/_authenticated/events/$eventId/')({
  beforeLoad: ({ context }) => {
    if (!can(context.user, 'events.view')) {
      throw redirect({ to: '/', replace: true });
    }
  },
  staticData: {
    title: 'Event',
    description: 'Times are in club time.',
  },
  component: EventScreen,
});
