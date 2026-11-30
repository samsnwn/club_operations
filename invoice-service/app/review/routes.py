"""Review queue API (PLAN.md §Phase 0.5): list open invoices, inspect one with
its suggestions, confirm/correct/reject. A thin HTTP layer over
`app.review.lifecycle`, which owns the rules; auth lives in `app.core.auth`.

Only CONFIRMED invoices are eligible for export — the human review point is
the gate between extraction and the accounting sheet (hard rules 1 and 3).
"""

import datetime as dt
import logging
import re
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.auth import current_reviewer
from app.core.errors import (
    ALREADY_DECIDED,
    INVOICE_NOT_FOUND,
    REQUIRED_FIELDS_MISSING,
    CodedHTTPException,
)
from app.db.base import get_db
from app.models.invoice import Invoice
from app.review import lifecycle
from app.review.lifecycle import (
    AlreadyDecided,
    InvoiceNotFound,
    RequiredFieldsMissing,
    Status,
)

router = APIRouter(tags=["review"])
log = logging.getLogger(__name__)


@router.get("/queue")
def list_queue(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[str, Depends(current_reviewer)],
) -> dict:
    rows = lifecycle.open_queue(db)
    return {"count": len(rows), "items": [lifecycle.view(row) for row in rows]}


@router.get("/queue/{invoice_id}")
def get_item(
    invoice_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[str, Depends(current_reviewer)],
) -> dict:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise CodedHTTPException(404, "Invoice not found", INVOICE_NOT_FOUND)
    return {**lifecycle.view(invoice), "extracted_text": invoice.extracted_text}


Amount = Annotated[
    Decimal | None, Field(allow_inf_nan=False, max_digits=12, decimal_places=2)
]

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _iso_date(value: object) -> dt.date | None:
    """ISO `YYYY-MM-DD` only; blank or null is absent. Pydantic's own `date`
    would also take numbers and datetime strings."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
        raise ValueError("Use an ISO date (YYYY-MM-DD)")
    return dt.date.fromisoformat(value.strip())


InvoiceDate = Annotated[dt.date | None, BeforeValidator(_iso_date)]


class ReviewPayload(BaseModel):
    """Final values: any field may be corrected before confirm. Values land
    in `*_final`; confirmed rows are the only exported rows."""

    model_config = ConfigDict(str_strip_whitespace=True)

    supplier: str | None = None
    invoice_number: str | None = None
    invoice_date: InvoiceDate = None
    due_date: InvoiceDate = None
    net: Amount = None
    vat: Amount = None
    gross: Amount = None
    category: str | None = None
    payment_method: str | None = None
    description: str | None = None


@router.post("/queue/{invoice_id}/confirm")
def confirm(
    invoice_id: int,
    payload: ReviewPayload,
    db: Annotated[Session, Depends(get_db)],
    reviewer: Annotated[str, Depends(current_reviewer)],
) -> dict:
    try:
        invoice = lifecycle.confirm(db, invoice_id, payload.model_dump(), reviewer)
    except InvoiceNotFound:
        raise CodedHTTPException(404, "Invoice not found", INVOICE_NOT_FOUND) from None
    except RequiredFieldsMissing as exc:
        raise CodedHTTPException(
            422,
            f"Required before confirming: {', '.join(exc.fields)}",
            REQUIRED_FIELDS_MISSING,
        ) from None
    except AlreadyDecided as exc:
        raise CodedHTTPException(
            409, f"Already {exc.status}", ALREADY_DECIDED
        ) from None
    log.info("Invoice %s confirmed by %s", invoice_id, reviewer)
    return {
        "id": invoice.id,
        "status": invoice.status,
        "reviewed_by": invoice.reviewed_by,
    }


@router.post("/queue/{invoice_id}/reject")
def reject(
    invoice_id: int,
    db: Annotated[Session, Depends(get_db)],
    reviewer: Annotated[str, Depends(current_reviewer)],
) -> dict:
    try:
        invoice = lifecycle.reject(db, invoice_id, reviewer)
    except InvoiceNotFound:
        raise CodedHTTPException(404, "Invoice not found", INVOICE_NOT_FOUND) from None
    except AlreadyDecided as exc:
        if exc.status == Status.CONFIRMED:
            raise CodedHTTPException(
                409,
                "Already confirmed — ask the accountant to fix the sheet instead",
                ALREADY_DECIDED,
            ) from None
        raise CodedHTTPException(
            409, f"Already {exc.status}", ALREADY_DECIDED
        ) from None
    return {"id": invoice.id, "status": invoice.status}
