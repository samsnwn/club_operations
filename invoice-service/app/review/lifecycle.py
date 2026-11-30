"""The invoice review lifecycle: the one module that owns review rules.

Statuses, required fields, suggestions, queue order, confirm/reject and the
awaiting-export count live here. Vocabulary follows `GLOSSARY.md` (suggestion,
required fields, needs attention, open). Only this module writes
`Invoice.status`; it raises domain errors and leaves HTTP to the routes.

Extraction output is a suggestion until a reviewer confirms it (hard rule 1),
and document contents are untrusted input (hard rule 7): unparsable amounts
and dates are dropped, never guessed.
"""

import datetime as dt
import re
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.invoice import Invoice


class Status(StrEnum):
    """needs_attention | pending_review → confirmed | rejected"""

    NEEDS_ATTENTION = "needs_attention"
    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


# Statuses still waiting for a review decision; review moves out of them once.
OPEN_STATUSES = (Status.NEEDS_ATTENTION, Status.PENDING_REVIEW)

# Fields extraction can suggest. The reviewer may also fill category, payment
# method and description, which extraction never suggests.
SUGGESTED_FIELDS = (
    "supplier",
    "invoice_number",
    "invoice_date",
    "due_date",
    "net",
    "vat",
    "gross",
)

# A confirmed invoice is export-eligible, so it must at least say who was paid,
# when and how much. The invoice number stays optional (till receipts).
REQUIRED_FIELDS = ("supplier", "invoice_date", "gross")

QUEUE_LIMIT = 200

_AMOUNT_FIELDS = frozenset({"net", "vat", "gross"})
# German `1.234,56`. At most 10 integer digits, so an amount always fits
# `Numeric(12,2)` and the confirm schema.
_GERMAN_AMOUNT = re.compile(r"\d{1,10},\d{2}")
_DATE_FIELDS = frozenset({"invoice_date", "due_date"})
# German `4.11.2026` / `04. 11. 26` (a two-digit year is 20YY) or ISO `2026-11-04`.
_GERMAN_DATE = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{2}|\d{4})")
_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


class InvoiceNotFound(Exception):
    """No invoice with the given id."""


class AlreadyDecided(Exception):
    """The invoice left the open statuses before this decision landed."""

    def __init__(self, status: Status) -> None:
        super().__init__(f"Already {status}")
        self.status = status


class RequiredFieldsMissing(Exception):
    """Confirm lacks required fields (names in `REQUIRED_FIELDS` order)."""

    def __init__(self, fields: list[str]) -> None:
        super().__init__(f"Required before confirming: {', '.join(fields)}")
        self.fields = fields


def parse_amount(raw: str) -> Decimal | None:
    """German decimal format `1.234,56` → Decimal('1234.56'); anything else
    (or more than 10 integer digits) → None. Never raises."""
    digits = raw.strip().replace(".", "")
    if not _GERMAN_AMOUNT.fullmatch(digits):
        return None
    return Decimal(digits.replace(",", "."))


def parse_date(raw: str) -> dt.date | None:
    """German `DD.MM.YY(YY)` or ISO `YYYY-MM-DD` → date; anything else
    (including impossible dates) → None. Never raises."""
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


def suggestions(invoice: Invoice) -> dict:
    return {
        name: value
        for name in SUGGESTED_FIELDS
        if (value := getattr(invoice, f"{name}_suggested")) is not None
    }


def missing_fields(invoice: Invoice) -> list[str]:
    """Required fields extraction did not suggest."""
    suggested = suggestions(invoice)
    return [name for name in REQUIRED_FIELDS if name not in suggested]


def suggest(invoice: Invoice, found: dict[str, str]) -> None:
    """Store extraction's raw matches as suggestions and set the first status:
    needs attention when a required field is missing, otherwise pending review."""
    for name in SUGGESTED_FIELDS:
        raw = found.get(name)
        if raw is None:
            continue
        if name in _AMOUNT_FIELDS:
            value = parse_amount(raw)
        elif name in _DATE_FIELDS:
            value = parse_date(raw)
        else:
            value = raw.strip() or None
        if value is not None:
            setattr(invoice, f"{name}_suggested", value)
    invoice.status = (
        Status.NEEDS_ATTENTION if missing_fields(invoice) else Status.PENDING_REVIEW
    )


def view(invoice: Invoice) -> dict:
    return {
        "id": invoice.id,
        "source": invoice.source,
        "status": invoice.status,
        "created_at": invoice.created_at.isoformat(),
        "suggestions": suggestions(invoice),
        "missing_fields": missing_fields(invoice),
    }


def open_queue(db: Session, limit: int | None = QUEUE_LIMIT) -> list[Invoice]:
    """Open invoices: needs-attention first, then oldest first. `limit=None`
    returns every match, for callers where a full count matters."""
    query = (
        db.query(Invoice)
        .filter(Invoice.status.in_(OPEN_STATUSES))
        .order_by(
            Invoice.status != Status.NEEDS_ATTENTION, Invoice.created_at, Invoice.id
        )
    )
    if limit is not None:
        query = query.limit(limit)
    return query.all()


def _decide(db: Session, invoice_id: int, values: dict) -> Invoice:
    """Apply a review decision only while the invoice is still open.

    The status check is part of the UPDATE itself, so two reviewers acting on
    the same invoice cannot both win; the loser gets `AlreadyDecided`.
    """
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise InvoiceNotFound(invoice_id)
    result = db.execute(
        update(Invoice)
        .where(Invoice.id == invoice_id, Invoice.status.in_(OPEN_STATUSES))
        .values(**values, reviewed_at=dt.datetime.now())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    db.refresh(invoice)
    if not result.rowcount:
        raise AlreadyDecided(Status(invoice.status))
    return invoice


def confirm(db: Session, invoice_id: int, values: dict, reviewer: str) -> Invoice:
    """Confirm with the reviewer's final values. Reviewer-confirmed data is the
    source of record for export (hard rule 1)."""
    finals = {
        name: value
        for name, value in values.items()
        if value is not None and not (isinstance(value, str) and not value.strip())
    }
    missing = [name for name in REQUIRED_FIELDS if name not in finals]
    if missing:
        raise RequiredFieldsMissing(missing)
    return _decide(
        db,
        invoice_id,
        {
            **{f"{name}_final": value for name, value in finals.items()},
            "status": Status.CONFIRMED,
            "reviewed_by": reviewer,
        },
    )


def reject(db: Session, invoice_id: int, reviewer: str) -> Invoice:
    """Reject: kept on file, never exported."""
    return _decide(db, invoice_id, {"status": Status.REJECTED, "reviewed_by": reviewer})


def awaiting_export(db: Session) -> int:
    """Confirmed invoices not yet exported."""
    return (
        db.query(Invoice)
        .filter(Invoice.status == Status.CONFIRMED, Invoice.exported_at.is_(None))
        .count()
    )
