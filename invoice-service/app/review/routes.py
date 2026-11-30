"""Review queue API (PLAN.md §Phase 0.5): list open invoices, inspect one with
its suggestions, confirm/correct/reject. A thin HTTP layer over
`app.review.lifecycle`, which owns the rules; auth lives in `app.core.auth`.

Only CONFIRMED invoices are eligible for export — the human review point is
the gate between extraction and the accounting sheet (hard rules 1 and 3).
"""

import logging
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.auth import current_reviewer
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
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {**lifecycle.view(invoice), "extracted_text": invoice.extracted_text}


Amount = Annotated[
    Decimal | None, Field(allow_inf_nan=False, max_digits=12, decimal_places=2)
]


class ReviewPayload(BaseModel):
    """Final values: any field may be corrected before confirm. Values land
    in `*_final`; confirmed rows are the only exported rows."""

    model_config = ConfigDict(str_strip_whitespace=True)

    supplier: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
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
        raise HTTPException(status_code=404, detail="Invoice not found") from None
    except RequiredFieldsMissing as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Required before confirming: {', '.join(exc.fields)}",
        ) from None
    except AlreadyDecided as exc:
        raise HTTPException(status_code=409, detail=f"Already {exc.status}") from None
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
        raise HTTPException(status_code=404, detail="Invoice not found") from None
    except AlreadyDecided as exc:
        if exc.status == Status.CONFIRMED:
            raise HTTPException(
                status_code=409,
                detail="Already confirmed — ask the accountant to fix the sheet instead",
            ) from None
        raise HTTPException(status_code=409, detail=f"Already {exc.status}") from None
    return {"id": invoice.id, "status": invoice.status}
