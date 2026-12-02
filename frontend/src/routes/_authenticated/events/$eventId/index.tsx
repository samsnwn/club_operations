import { createFileRoute } from '@tanstack/react-router';

import { EventScreen } from '../../../../screens';
import { requirePermission } from '../../../-requirePermission';

export const Route = createFileRoute('/_authenticated/events/$eventId/')({
  beforeLoad: requirePermission('events.view'),
  staticData: {
    title: 'Event',
    description: 'Times are in club time.',
  },
  component: EventScreen,
});
