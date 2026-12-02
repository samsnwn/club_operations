import { createFileRoute } from '@tanstack/react-router';

import { StaffScreen } from '../../screens';
import { requirePermission } from '../-requirePermission';

// Users without `staff.manage` never render this screen, even by typed URL.
export const Route = createFileRoute('/_authenticated/staff')({
  beforeLoad: requirePermission('staff.manage'),
  staticData: {
    title: 'Internal accounts',
    description: 'Create staff accounts and manage access.',
  },
  component: StaffScreen,
});
