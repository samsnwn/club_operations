import { createFileRoute, redirect } from '@tanstack/react-router';

import { can } from '../../auth';
import { StaffScreen } from '../../screens';

// Users without `staff.manage` never render this screen, even by typed URL.
export const Route = createFileRoute('/_authenticated/staff')({
  beforeLoad: ({ context }) => {
    if (!can(context.user, 'staff.manage')) {
      throw redirect({ to: '/', replace: true });
    }
  },
  staticData: {
    title: 'Internal accounts',
    description: 'Create staff accounts and manage access.',
  },
  component: StaffScreen,
});
