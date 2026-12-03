import { createFileRoute } from '@tanstack/react-router';

import { InvoiceWorkspace } from '../../../InvoiceWorkspace';
import { requirePermission } from '../../-requirePermission';

// Users without `invoices.review` never render this screen, even by typed URL.
export const Route = createFileRoute('/_authenticated/invoices/')({
  beforeLoad: requirePermission('invoices.review'),
  staticData: {
    title: 'Invoice review',
    description:
      'Import captured invoices, check the suggestions, and confirm what is ready for export.',
  },
  component: InvoiceWorkspace,
});
