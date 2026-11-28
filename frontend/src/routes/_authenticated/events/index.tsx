import {
  createFileRoute,
  redirect,
  type SearchSchemaInput,
} from '@tanstack/react-router';

import { can } from '../../../auth';
import { monthOf, parseMonth, todayIso } from '../../../eventDates';
import { EventsScreen } from '../../../screens';

type EventsSearch = { view: 'list' | 'month'; month: string };

export const Route = createFileRoute('/_authenticated/events/')({
  beforeLoad: ({ context }) => {
    if (!can(context.user, 'events.view')) {
      throw redirect({ to: '/', replace: true });
    }
  },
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
