import { createFileRoute } from '@tanstack/react-router';

import { InvoiceScreen } from '../../../../screens';
import { requirePermission } from '../../../-requirePermission';

export const Route = createFileRoute('/_authenticated/invoices/$invoiceId/')({
  beforeLoad: requirePermission('invoices.review'),
  staticData: {
    title: 'Invoice review',
    description: 'Check the extracted values against the original invoice.',
  },
  component: InvoiceScreen,
});
