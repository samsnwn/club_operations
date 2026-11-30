# Review lifecycle rules, through the module's public interface only.

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.invoice import Invoice
from app.review.lifecycle import (
    QUEUE_LIMIT,
    AlreadyDecided,
    InvoiceNotFound,
    RequiredFieldsMissing,
    Status,
    awaiting_export,
    confirm,
    missing_fields,
    open_queue,
    parse_amount,
    parse_date,
    reject,
    suggest,
)

# Deliberately fake invoice data (hard rule 4).
FULL_MATCH = {
    "supplier": "Musterveu GmbH",
    "invoice_number": "2026-118",
    "invoice_date": "01.11.2026",
    "net": "1.000,00",
    "vat": "190,00",
    "gross": "1.190,00",
}
VALID_REVIEW = {
    "supplier": "Musterveu GmbH",
    "invoice_date": dt.date(2026, 11, 1),
    "gross": Decimal("1190.00"),
}


@pytest.fixture(name="db")
def db_fixture() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


_hashes = iter(range(1, 10**6))


def _add(db: Session, found: dict[str, str], **columns: object) -> Invoice:
    invoice = Invoice(source="test", content_hash=f"{next(_hashes):064x}", **columns)
    suggest(invoice, found)
    db.add(invoice)
    db.commit()
    return invoice


def test_suggest_sets_pending_review_when_required_fields_are_present() -> None:
    invoice = Invoice()
    suggest(invoice, FULL_MATCH)
    assert invoice.status == Status.PENDING_REVIEW
    assert invoice.gross_suggested == Decimal("1190.00")
    assert invoice.invoice_date_suggested == dt.date(2026, 11, 1)
    assert missing_fields(invoice) == []


def test_suggest_sets_needs_attention_when_a_required_field_is_missing() -> None:
    invoice = Invoice()
    suggest(invoice, {"supplier": "  Musterveu GmbH  ", "invoice_date": " "})
    assert invoice.status == Status.NEEDS_ATTENTION
    assert invoice.supplier_suggested == "Musterveu GmbH"
    assert invoice.invoice_date_suggested is None
    assert missing_fields(invoice) == ["invoice_date", "gross"]


def test_suggest_ignores_unknown_keys() -> None:
    invoice = Invoice()
    suggest(invoice, {**FULL_MATCH, "status": "confirmed", "content_hash": "x"})
    assert invoice.status == Status.PENDING_REVIEW
    assert invoice.content_hash is None


def test_unparsable_amounts_are_dropped() -> None:
    invoice = Invoice()
    suggest(invoice, {**FULL_MATCH, "net": "1,2", "gross": "12345678901,00"})
    assert invoice.net_suggested is None
    assert invoice.gross_suggested is None
    assert invoice.vat_suggested == Decimal("190.00")
    assert invoice.status == Status.NEEDS_ATTENTION
    assert missing_fields(invoice) == ["gross"]


def test_suggest_stores_dates_and_drops_unparsable_ones() -> None:
    invoice = Invoice()
    suggest(invoice, {**FULL_MATCH, "due_date": "2026-11-16"})
    assert invoice.due_date_suggested == dt.date(2026, 11, 16)

    invoice = Invoice()
    suggest(invoice, {**FULL_MATCH, "invoice_date": "31.02.2026", "due_date": "soon"})
    assert invoice.invoice_date_suggested is None
    assert invoice.due_date_suggested is None
    assert invoice.status == Status.NEEDS_ATTENTION
    assert missing_fields(invoice) == ["invoice_date"]


def test_confirm_writes_final_values_and_reviewer(db: Session) -> None:
    invoice = _add(db, FULL_MATCH)
    before = dt.datetime.now()
    confirmed = confirm(
        db,
        invoice.id,
        {
            **VALID_REVIEW,
            "supplier": "Musterveru GmbH",
            "due_date": dt.date(2026, 11, 16),
            "category": None,
        },
        "owner",
    )
    assert confirmed.status == Status.CONFIRMED
    assert confirmed.supplier_final == "Musterveru GmbH"
    assert confirmed.invoice_date_final == dt.date(2026, 11, 1)
    assert confirmed.due_date_final == dt.date(2026, 11, 16)
    assert confirmed.gross_final == Decimal("1190.00")
    assert confirmed.category_final is None
    assert confirmed.reviewed_by == "owner"
    assert confirmed.reviewed_at >= before


@pytest.mark.parametrize(
    ("values", "missing"),
    [
        ({}, ["supplier", "invoice_date", "gross"]),
        ({**VALID_REVIEW, "supplier": None}, ["supplier"]),
        (
            {**VALID_REVIEW, "supplier": "   ", "invoice_date": ""},
            ["supplier", "invoice_date"],
        ),
    ],
)
def test_confirm_requires_the_required_fields(
    db: Session, values: dict, missing: list[str]
) -> None:
    invoice = _add(db, FULL_MATCH)
    with pytest.raises(RequiredFieldsMissing) as raised:
        confirm(db, invoice.id, values, "owner")
    assert raised.value.fields == missing
    db.refresh(invoice)
    assert invoice.status == Status.PENDING_REVIEW
    assert invoice.reviewed_by is None


def test_confirm_after_reject_is_already_decided(db: Session) -> None:
    invoice = _add(db, FULL_MATCH)
    assert reject(db, invoice.id, "owner").status == Status.REJECTED
    with pytest.raises(AlreadyDecided) as raised:
        confirm(db, invoice.id, VALID_REVIEW, "admin")
    assert raised.value.status == Status.REJECTED
    db.refresh(invoice)
    assert (invoice.supplier_final, invoice.reviewed_by) == (None, "owner")


def test_reject_after_confirm_is_already_decided(db: Session) -> None:
    invoice = _add(db, FULL_MATCH)
    confirm(db, invoice.id, VALID_REVIEW, "owner")
    with pytest.raises(AlreadyDecided) as raised:
        reject(db, invoice.id, "admin")
    assert raised.value.status == Status.CONFIRMED
    db.refresh(invoice)
    assert (invoice.status, invoice.reviewed_by) == (Status.CONFIRMED, "owner")


def test_unknown_invoice_is_not_found(db: Session) -> None:
    with pytest.raises(InvoiceNotFound):
        confirm(db, 9999, VALID_REVIEW, "owner")
    with pytest.raises(InvoiceNotFound):
        reject(db, 9999, "owner")


def test_open_queue_lists_open_invoices_attention_first(db: Session) -> None:
    created = dt.datetime(2026, 11, 1)
    old_ready = _add(db, FULL_MATCH, created_at=created)
    new_attention = _add(db, {}, created_at=created + dt.timedelta(days=2))
    old_attention = _add(db, {}, created_at=created + dt.timedelta(days=1))
    new_ready = _add(db, FULL_MATCH, created_at=created + dt.timedelta(days=1))
    confirmed = _add(db, FULL_MATCH, created_at=created)
    rejected = _add(db, FULL_MATCH, created_at=created)
    confirm(db, confirmed.id, VALID_REVIEW, "owner")
    reject(db, rejected.id, "owner")

    expected = [old_attention, new_attention, old_ready, new_ready]
    assert [row.id for row in open_queue(db)] == [row.id for row in expected]
    assert [row.id for row in open_queue(db, limit=2)] == [
        old_attention.id,
        new_attention.id,
    ]
    assert len(open_queue(db, limit=None)) == 4


def test_open_queue_caps_at_queue_limit_unless_limit_is_none(db: Session) -> None:
    for _ in range(QUEUE_LIMIT + 1):
        _add(db, FULL_MATCH)
    assert len(open_queue(db)) == QUEUE_LIMIT
    assert len(open_queue(db, limit=None)) == QUEUE_LIMIT + 1


def test_awaiting_export_counts_unexported_confirmed_invoices_only(
    db: Session,
) -> None:
    waiting = _add(db, FULL_MATCH)
    exported = _add(db, FULL_MATCH)
    rejected = _add(db, FULL_MATCH)
    _add(db, FULL_MATCH)  # still open
    _add(db, {})  # needs attention
    confirm(db, waiting.id, VALID_REVIEW, "owner")
    confirm(db, exported.id, VALID_REVIEW, "owner")
    reject(db, rejected.id, "owner")
    exported.exported_at = dt.datetime.now()
    db.commit()
    assert awaiting_export(db) == 1


@pytest.mark.parametrize(
    ("raw", "amount"),
    [
        ("1.234,56", Decimal("1234.56")),
        ("0,99", Decimal("0.99")),
        (" 9999.999.999,99 ", Decimal("9999999999.99")),
        ("99.999.999.999,99", None),  # 11 integer digits
        ("1234.56", None),
        ("1,2", None),
        ("", None),
        ("abc", None),
        ("€ 12,00", None),
    ],
)
def test_parse_amount(raw: str, amount: Decimal | None) -> None:
    assert parse_amount(raw) == amount


@pytest.mark.parametrize(
    ("raw", "date"),
    [
        ("04.11.2026", dt.date(2026, 11, 4)),
        ("4.11.2026", dt.date(2026, 11, 4)),
        ("4.1.26", dt.date(2026, 1, 4)),
        ("04.11.26", dt.date(2026, 11, 4)),
        ("04. 11. 26", dt.date(2026, 11, 4)),
        (" 04.11.2026 ", dt.date(2026, 11, 4)),
        ("2026-11-04", dt.date(2026, 11, 4)),
        ("31.02.2026", None),
        ("2026-02-30", None),
        ("2026-11-4", None),
        ("04.11.026", None),
        ("04.11.20260", None),
        ("4/11/26", None),
        ("04.11.2026 fällig", None),
        ("", None),
        ("abc", None),
    ],
)
def test_parse_date(raw: str, date: dt.date | None) -> None:
    assert parse_date(raw) == date
