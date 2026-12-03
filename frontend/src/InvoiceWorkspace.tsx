import { Link, useNavigate } from '@tanstack/react-router';
import { useCallback, useEffect, useState } from 'react';

import { parseAmount } from './amounts';
import { request } from './api';
import { formatInvoiceDate, parseInvoiceDate } from './invoiceDates';

type Invoice = {
  id: number;
  source: string;
  status: string;
  created_at: string;
  suggestions: Record<string, string | number>;
  missing_fields: string[];
};

type QueueResponse = { count: number; items: Invoice[] };
type InvoiceDetail = Invoice & { extracted_text: string | null };
type ReviewValues = Record<string, string>;

const reviewFields = [
  ['supplier', 'Supplier'],
  ['invoice_number', 'Invoice number'],
  ['invoice_date', 'Invoice date'],
  ['due_date', 'Due date'],
  ['net', 'Net'],
  ['vat', 'VAT'],
  ['gross', 'Gross'],
  ['category', 'Category'],
  ['payment_method', 'Payment method'],
  ['description', 'Description'],
] as const;

const amountFields = new Set(['net', 'vat', 'gross']);
const dateFields = new Set(['invoice_date', 'due_date']);

const fieldLabels: Record<string, string> = Object.fromEntries(reviewFields);

/** Maps invoice-service statuses onto the badge palette (docs/design-system.md). */
function statusTone(status: string) {
  if (status === 'needs_attention') return 'badge-warning';
  if (status === 'confirmed') return 'badge-success';
  if (status === 'rejected') return 'badge-danger';
  return 'badge-info';
}

/** Ingestion channel names from GLOSSARY.md. */
const sourceLabels: Record<string, string> = {
  drive: 'Invoice folder',
  drop_folder: 'Local inbox',
};

function missingSummary(missing: string[]) {
  if (missing.length === 0) return 'All required fields suggested';
  return `Missing: ${missing.map((field) => fieldLabels[field] ?? field).join(', ')}`;
}

/** The review queue at /invoices, or one invoice's review at /invoices/<id>. */
export function InvoiceWorkspace({ invoiceId }: { invoiceId?: string }) {
  const navigate = useNavigate();
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [selected, setSelected] = useState<InvoiceDetail | null>(null);
  const [values, setValues] = useState<ReviewValues>({});
  const [invalidDates, setInvalidDates] = useState<Set<string>>(new Set());
  const [message, setMessage] = useState(
    invoiceId ? `Loading invoice #${invoiceId}…` : 'Loading review queue…',
  );
  const [busy, setBusy] = useState(false);
  const [importing, setImporting] = useState(false);

  const fail = useCallback((error: unknown, fallback: string) => {
    setMessage(error instanceof Error ? error.message : fallback);
  }, []);

  const loadQueue = useCallback(async () => {
    try {
      const queue = await request<QueueResponse>('/invoices/queue');
      setInvoices(queue.items);
      setMessage(
        `${queue.count} invoice${queue.count === 1 ? '' : 's'} awaiting review`,
      );
    } catch (error) {
      fail(error, 'Unable to load invoices');
    }
  }, [fail]);

  const loadInvoice = useCallback(
    async (id: string) => {
      setBusy(true);
      try {
        const detail = await request<InvoiceDetail>(
          `/invoices/${encodeURIComponent(id)}`,
        );
        const nextValues: ReviewValues = {};
        for (const [field] of reviewFields) {
          const value = detail.suggestions[field];
          if (value === undefined) nextValues[field] = '';
          else if (dateFields.has(field))
            nextValues[field] = formatInvoiceDate(String(value)) ?? '';
          else nextValues[field] = String(value);
        }
        setSelected(detail);
        setValues(nextValues);
        setInvalidDates(new Set());
        setMessage(`Reviewing invoice #${detail.id}`);
      } catch (error) {
        fail(error, 'Unable to load invoice');
      } finally {
        setBusy(false);
      }
    },
    [fail],
  );

  useEffect(() => {
    // Same refresh as every later one, deferred a tick so the mount fetch is
    // an async continuation rather than a synchronous effect body call.
    void Promise.resolve().then(() =>
      invoiceId ? loadInvoice(invoiceId) : loadQueue(),
    );
  }, [invoiceId, loadInvoice, loadQueue]);

  const updateValue = (field: string, value: string) => {
    setValues((current) => ({ ...current, [field]: value }));
    setInvalidDates((current) => {
      if (!current.has(field)) return current;
      const next = new Set(current);
      next.delete(field);
      return next;
    });
  };

  const reviewInvoice = async (action: 'confirm' | 'reject') => {
    if (!selected) return;
    if (action === 'confirm') {
      const invalid = new Set(
        reviewFields
          .map(([field]) => field)
          .filter(
            (field) =>
              dateFields.has(field) &&
              values[field]?.trim() &&
              parseInvoiceDate(values[field]) === null,
          ),
      );
      setInvalidDates(invalid);
      if (invalid.size > 0) return;
    }
    setBusy(true);
    try {
      if (action === 'confirm') {
        const payload: Record<string, string | number> = {};
        for (const [field] of reviewFields) {
          const value = values[field]?.trim();
          if (!value) continue;
          if (dateFields.has(field)) {
            payload[field] = parseInvoiceDate(value) as string;
          } else if (amountFields.has(field)) {
            const parsed = parseAmount(value);
            if (parsed === null) {
              setMessage(
                `Enter ${field} as 1234,56 or 1234.56 — "${value}" is not a clear amount`,
              );
              return;
            }
            payload[field] = parsed;
          } else {
            payload[field] = value;
          }
        }
        await request(`/invoices/${selected.id}/confirm`, {
          method: 'POST',
          body: JSON.stringify(payload),
        });
      } else {
        await request(`/invoices/${selected.id}/reject`, { method: 'POST' });
      }
      await navigate({ to: '/invoices' });
    } catch (error) {
      fail(error, 'Unable to save review');
    } finally {
      setBusy(false);
    }
  };

  const importInvoices = async () => {
    setBusy(true);
    setImporting(true);
    try {
      const result = await request<{ new_invoices: number }>(
        '/invoices/import',
        {
          method: 'POST',
        },
      );
      setMessage(
        `${result.new_invoices} new invoice${result.new_invoices === 1 ? '' : 's'} imported`,
      );
      await loadQueue();
    } catch (error) {
      fail(error, 'Import failed');
    } finally {
      setImporting(false);
      setBusy(false);
    }
  };

  const rejectInvoice = async (id: number) => {
    setBusy(true);
    try {
      await request(`/invoices/${id}/reject`, { method: 'POST' });
      await loadQueue();
    } catch (error) {
      fail(error, 'Unable to reject invoice');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="workspace-toolbar">
        <p className="status" role="status">
          {message}
        </p>
        {!invoiceId && (
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void importInvoices()}
            disabled={busy}
            aria-busy={importing}
          >
            {importing ? 'Importing…' : 'Import invoices'}
          </button>
        )}
      </div>
      {invoiceId && !selected ? (
        <Link to="/invoices" className="btn btn-ghost">
          ← Back to queue
        </Link>
      ) : selected ? (
        <section className="card review-panel" aria-label="Review invoice">
          <div className="panel-header">
            <div>
              <p className="eyebrow">
                Invoice #{selected.id} ·{' '}
                {sourceLabels[selected.source] ?? selected.source}
              </p>
              <h2>Check and confirm the extracted values</h2>
            </div>
            <Link to="/invoices" className="btn btn-ghost">
              ← Back to queue
            </Link>
          </div>
          <div className="review-grid">
            {reviewFields.map(([field, label]) => (
              // A div, not a wrapping label, so the inline error stays out of
              // the input's accessible name.
              <div
                className={`field ${field === 'description' ? 'wide-field' : ''}`}
                key={field}
              >
                <label htmlFor={`review-${field}`}>{label}</label>
                {field === 'description' ? (
                  <textarea
                    id={`review-${field}`}
                    className="input"
                    value={values[field] ?? ''}
                    onChange={(event) => updateValue(field, event.target.value)}
                  />
                ) : (
                  <input
                    id={`review-${field}`}
                    className={`input ${amountFields.has(field) ? 'numeric' : ''}`}
                    inputMode={amountFields.has(field) ? 'decimal' : undefined}
                    value={values[field] ?? ''}
                    aria-invalid={invalidDates.has(field) ? 'true' : undefined}
                    aria-describedby={
                      invalidDates.has(field) ? `${field}-error` : undefined
                    }
                    onChange={(event) => updateValue(field, event.target.value)}
                  />
                )}
                {invalidDates.has(field) && (
                  <span className="field-error" id={`${field}-error`}>
                    Use DD.MM.YY
                  </span>
                )}
              </div>
            ))}
          </div>
          <details className="source-text">
            <summary>Show extracted source text</summary>
            <pre>{selected.extracted_text || 'No text was extracted.'}</pre>
          </details>
          <div className="original-preview">
            <h3>Original invoice</h3>
            <iframe
              title={`Original invoice ${selected.id}`}
              src={`/api/v1/invoices/${selected.id}/original`}
            />
          </div>
          <div className="review-actions">
            <button
              type="button"
              className="btn btn-danger"
              disabled={busy}
              onClick={() => void reviewInvoice('reject')}
            >
              Reject
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy}
              aria-busy={busy}
              onClick={() => void reviewInvoice('confirm')}
            >
              {busy ? 'Saving…' : 'Confirm invoice'}
            </button>
          </div>
        </section>
      ) : (
        <section className="invoice-list" aria-label="Invoices awaiting review">
          {invoices.length === 0 ? (
            <div className="empty-state">
              <h2>All caught up</h2>
              <p>No invoices are waiting for review.</p>
            </div>
          ) : (
            invoices.map((invoice) => (
              <article
                className="card card-interactive invoice-card"
                key={invoice.id}
              >
                <Link
                  to="/invoices/$invoiceId"
                  params={{ invoiceId: String(invoice.id) }}
                  className="invoice-select"
                >
                  <span className="invoice-summary">
                    <span className="eyebrow">
                      Invoice #{invoice.id} ·{' '}
                      {sourceLabels[invoice.source] ?? invoice.source}
                    </span>
                    <strong>
                      {invoice.suggestions.supplier ??
                        'Supplier not recognised'}
                    </strong>
                    <span className="invoice-missing">
                      {missingSummary(invoice.missing_fields)}
                    </span>
                  </span>
                  <span className={`badge ${statusTone(invoice.status)}`}>
                    {invoice.status.replace('_', ' ')}
                  </span>
                </Link>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  disabled={busy}
                  onClick={() => void rejectInvoice(invoice.id)}
                >
                  Reject
                </button>
              </article>
            ))
          )}
        </section>
      )}
    </>
  );
}
