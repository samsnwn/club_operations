"""Internal invoice-service endpoints used by the main backend facade."""

import threading
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.auth import internal_token
from app.core.config import get_settings
from app.core.errors import (
    DRIVE_ACCESS_REFUSED,
    DRIVE_UNAVAILABLE,
    IMPORT_RUNNING,
    INVOICE_NOT_FOUND,
    CodedHTTPException,
)
from app.db.base import get_db
from app.ingestion import pipeline
from app.ingestion.drive import DriveAccessRefused, DriveUnavailable
from app.models.invoice import Invoice, attachment_path

router = APIRouter(prefix="/internal/invoices", tags=["internal"])

# One import at a time: a run can take minutes (OCR), and a second concurrent
# run would OCR every file twice. Process-local by design (the service runs as
# a single process); `ingest_file` treats a unique-constraint collision as a
# duplicate, which is the backstop if that ever changes.
_import_lock = threading.Lock()


@router.post("/import")
def import_invoices(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[None, Depends(internal_token)],
) -> dict:
    """Import from the invoice folder (or the local inbox in development).
    A broken Drive connection fails visibly instead of reporting 0 new."""
    if not _import_lock.acquire(blocking=False):
        raise CodedHTTPException(409, "An import is already running", IMPORT_RUNNING)
    try:
        return {"new_invoices": pipeline.import_invoices(db)}
    except DriveUnavailable as exc:
        raise CodedHTTPException(503, str(exc), DRIVE_UNAVAILABLE) from exc
    except DriveAccessRefused as exc:
        raise CodedHTTPException(502, str(exc), DRIVE_ACCESS_REFUSED) from exc
    finally:
        _import_lock.release()


@router.get("/{invoice_id}/original")
def original_file(
    invoice_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[None, Depends(internal_token)],
) -> FileResponse:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise CodedHTTPException(404, "Invoice not found", INVOICE_NOT_FOUND)
    path = attachment_path(get_settings().attachments_dir, invoice.content_hash)
    if not path.is_file():
        raise CodedHTTPException(404, "Original file not found", INVOICE_NOT_FOUND)
    media_type = "application/octet-stream"
    with path.open("rb") as file:
        header = file.read(12)
    if header.startswith(b"%PDF"):
        media_type = "application/pdf"
    elif header.startswith(b"\x89PNG"):
        media_type = "image/png"
    elif header.startswith(b"\xff\xd8\xff"):
        media_type = "image/jpeg"
    elif header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        media_type = "image/webp"
    elif _is_text(path):
        # Text captures (drop-folder fixtures) preview inline; served as an
        # opaque download they made the review screen open a save dialog.
        media_type = "text/plain; charset=utf-8"
    # Captures are untrusted input: never let the browser sniff a different,
    # active type out of them.
    return FileResponse(
        path, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"}
    )


def _is_text(path: Path) -> bool:
    """True when the whole file is UTF-8 without NUL bytes (captures are
    size-capped at ingestion, so reading the file is bounded)."""
    data = path.read_bytes()
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True
