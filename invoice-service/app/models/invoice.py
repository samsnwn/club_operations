"""SQLAlchemy model for invoices and the attachment storage path.

`Invoice` holds one capture from ingestion through review to export. The
review rules (statuses, required fields, suggestions) live in
`app.review.lifecycle`, the only module that writes `status`.
"""

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import DateTime, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

Money = Numeric(12, 2)


class Invoice(Base):
    """One captured invoice, from ingestion through review to export."""

    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("content_hash", name="uq_invoice_content_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    # Capture provenance
    source: Mapped[str] = mapped_column(String(16))  # 'drive' | 'drop_folder'
    content_hash: Mapped[str] = mapped_column(String(64))
    # Drive reports MD5 checksums, so new invoice-folder files are recognised
    # by MD5 before downloading them.
    content_md5: Mapped[str | None] = mapped_column(String(32), index=True)
    # Where the original lives in its channel (the Drive file ID), if anywhere.
    source_ref: Mapped[str | None] = mapped_column(String(128))

    # Suggestions from extraction (never authoritative until confirmed)
    supplier_suggested: Mapped[str | None] = mapped_column(String(255))
    invoice_number_suggested: Mapped[str | None] = mapped_column(String(64))
    invoice_date_suggested: Mapped[str | None] = mapped_column(String(32))
    due_date_suggested: Mapped[str | None] = mapped_column(String(32))
    net_suggested: Mapped[Decimal | None] = mapped_column(Money)
    vat_suggested: Mapped[Decimal | None] = mapped_column(Money)
    gross_suggested: Mapped[Decimal | None] = mapped_column(Money)

    # needs_attention | pending_review → confirmed | rejected (lifecycle.Status)
    status: Mapped[str] = mapped_column(String(24))
    # Final reviewed values (corrections allowed before confirm).
    supplier_final: Mapped[str | None] = mapped_column(String(255))
    invoice_number_final: Mapped[str | None] = mapped_column(String(64))
    invoice_date_final: Mapped[str | None] = mapped_column(String(32))
    due_date_final: Mapped[str | None] = mapped_column(String(32))
    net_final: Mapped[Decimal | None] = mapped_column(Money)
    vat_final: Mapped[Decimal | None] = mapped_column(Money)
    gross_final: Mapped[Decimal | None] = mapped_column(Money)
    category_final: Mapped[str | None] = mapped_column(String(64))
    payment_method_final: Mapped[str | None] = mapped_column(String(64))
    description_final: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(64))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    exported_at: Mapped[datetime | None] = mapped_column(DateTime)

    # Text layer (Tesseract OCR output or PDF text) kept for audit/retraining.
    extracted_text: Mapped[str | None] = mapped_column(Text)


def attachment_path(base_dir: str | Path, content_hash: str) -> Path:
    """Deterministic storage path for an original capture file."""
    return Path(base_dir) / content_hash[:2] / content_hash
