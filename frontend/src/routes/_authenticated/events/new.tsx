import { createFileRoute } from '@tanstack/react-router';

import { EventForm } from '../../../EventForm';
import { requirePermission } from '../../-requirePermission';

// Users without `events.edit` never render the form, even by typed URL.
export const Route = createFileRoute('/_authenticated/events/new')({
  beforeLoad: requirePermission('events.edit'),
  staticData: {
    title: 'New event',
    description: 'Enter the date and times in club time.',
  },
  component: EventForm,
});
