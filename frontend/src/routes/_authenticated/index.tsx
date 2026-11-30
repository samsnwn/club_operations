import { createFileRoute } from '@tanstack/react-router';

import { DashboardScreen } from '../../screens';

export const Route = createFileRoute('/_authenticated/')({
  staticData: {
    title: 'Home',
    description: 'Open a module. More are on the way.',
  },
  component: DashboardScreen,
});
