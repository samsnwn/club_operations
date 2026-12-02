import { createFileRoute } from '@tanstack/react-router';

import { EditEventScreen } from '../../../../screens';
import { requirePermission } from '../../../-requirePermission';

// Users without `events.edit` never render the form, even by typed URL.
export const Route = createFileRoute('/_authenticated/events/$eventId/edit')({
  beforeLoad: requirePermission('events.edit'),
  staticData: {
    title: 'Edit event',
    description: 'Enter the date and times in club time.',
  },
  component: EditEventScreen,
});
