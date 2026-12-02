import {
  createFileRoute,
  type SearchSchemaInput,
} from '@tanstack/react-router';

import { monthOf, parseMonth, todayIso } from '../../../eventDates';
import { EventsScreen } from '../../../screens';
import { requirePermission } from '../../-requirePermission';

type EventsSearch = { view: 'list' | 'month'; month: string };

export const Route = createFileRoute('/_authenticated/events/')({
  beforeLoad: requirePermission('events.view'),
  // Both params are optional in links; missing or invalid values fall back
  // to the list and the current month.
  validateSearch: (
    search: { view?: EventsSearch['view']; month?: string } & SearchSchemaInput,
  ): EventsSearch => ({
    view: search.view === 'month' ? 'month' : 'list',
    month: parseMonth(search.month) ?? monthOf(todayIso()),
  }),
  staticData: {
    title: 'Events',
    description: 'Upcoming events and the month calendar, in club time.',
  },
  component: EventsScreen,
});
