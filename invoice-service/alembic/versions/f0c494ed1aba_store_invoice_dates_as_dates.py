"""store invoice dates as dates

The four `*_date_*` columns change from free text to `Date`. Every value is
parsed (German `DD.MM.YY(YY)` or ISO) and stored as `YYYY-MM-DD`; values that
won't parse become NULL, except on confirmed invoices, whose final dates are
export-eligible: one that won't parse aborts the upgrade before anything
changes. Open rows are re-triaged afterwards.

Revision ID: f0c494ed1aba
Revises: 2f6a8c4e1b7d
"""

import datetime as dt
import re
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f0c494ed1aba"
down_revision: str | None = "2f6a8c4e1b7d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FINAL_COLUMNS = ("invoice_date_final", "due_date_final")
DATE_COLUMNS = ("invoice_date_suggested", "due_date_suggested", *FINAL_COLUMNS)
# Frozen copy of the review lifecycle's REQUIRED_FIELDS at this revision.
REQUIRED_FIELDS = ("supplier", "invoice_date", "gross")
TEXT = sa.String(length=32)

# Frozen copy of the review lifecycle's parse_date at this revision.
_GERMAN_DATE = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{2}|\d{4})")
_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def _parse_date(raw: str) -> dt.date | None:
    text = raw.strip()
    if match := _GERMAN_DATE.fullmatch(text):
        day, month, year = match.groups()
        year = f"20{year}" if len(year) == 2 else year
    elif match := _ISO_DATE.fullmatch(text):
        year, month, day = match.groups()
    else:
        return None
    try:
        return dt.date(int(year), int(month), int(day))
    except ValueError:
        return None


def upgrade() -> None:
    bind = op.get_bind()
    rows = (
        bind.execute(
            sa.text(f"SELECT id, status, {', '.join(DATE_COLUMNS)} FROM invoices")
        )
        .mappings()
        .all()
    )
    # Validate before any schema change, so an abort leaves the database as is.
    for row in rows:
        if row["status"] != "confirmed":
            continue
        for column in FINAL_COLUMNS:
            raw = row[column]
            if raw is not None and _parse_date(raw) is None:
                raise RuntimeError(
                    f"Invoice {row['id']} is confirmed with {column} {raw!r}, "
                    "which is not a date; correct it before upgrading"
                )

    # Batch mode copies the table with CAST(... AS DATE), which turns SQLite
    # text into a number; the parsed values are written back afterwards.
    with op.batch_alter_table("invoices") as batch:
        for column in DATE_COLUMNS:
            batch.alter_column(column, type_=sa.Date(), existing_type=TEXT)
    invoices = sa.table(
        "invoices",
        sa.column("id", sa.Integer()),
        *(sa.column(column, sa.Date()) for column in DATE_COLUMNS),
    )
    if rows:
        bind.execute(
            invoices.update().where(invoices.c.id == sa.bindparam("row_id")),
            [
                {
                    "row_id": row["id"],
                    **{
                        column: None
                        if row[column] is None
                        else _parse_date(row[column])
                        for column in DATE_COLUMNS
                    },
                }
                for row in rows
            ],
        )

    # Unparseable invoice-date suggestions are gone; re-triage open rows by
    # the rule of 4c2e7a9b1d3f. Reviewed rows keep their status.
    missing_required = " OR ".join(
        f"{name}_suggested IS NULL" for name in REQUIRED_FIELDS
    )
    op.execute(
        "UPDATE invoices SET status = CASE WHEN "
        f"{missing_required} THEN 'needs_attention' ELSE 'pending_review' END "
        "WHERE status IN ('needs_attention', 'pending_review')"
    )


def downgrade() -> None:
    # Dates are stored as `YYYY-MM-DD` text, which survives the cast to text.
    with op.batch_alter_table("invoices") as batch:
        for column in DATE_COLUMNS:
            batch.alter_column(column, type_=TEXT, existing_type=sa.Date())
