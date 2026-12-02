# Invoice service — API + pipeline tests against a temporary SQLite store.

import datetime as dt
import os
import time
from pathlib import Path
from tempfile import mkdtemp

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import invoices as invoice_routes
from app.core.auth import MAX_REVIEWER_LENGTH
from app.core.config import DEFAULT_INTERNAL_TOKEN, get_settings
from app.db.base import Base, SessionLocal, engine
from app.ingestion import pipeline
from app.ingestion.capture import CapturedFile
from app.ingestion.drop_folder import DropFolderSource
from app.ingestion.pipeline import import_from, ingest_file
from app.main import create_app
from app.models.invoice import Invoice, attachment_path
from app.notify.digest import build_digest
from app.review import lifecycle

# Deliberately fake club invoices (hard rule 4).
FIXTURES_DIR = Path(__file__).parent / "fixtures" / "invoices"


def _capture(content: bytes) -> CapturedFile:
    return CapturedFile(source="test", filename="capture.bin", content=content)


@pytest.fixture(name="db")
def db_fixture() -> Session:
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        Base.metadata.drop_all(engine)


@pytest.fixture(name="client")
def client_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(tmp_path / "attachments"))
    get_settings.cache_clear()
    Base.metadata.create_all(engine)

    return TestClient(create_app())


def run_fixture_ingest(db: Session) -> int:
    source = DropFolderSource(
        FIXTURES_DIR,
        max_attachment_bytes=get_settings().max_attachment_bytes,
        settle_seconds=0,
    )
    return import_from(db, source)


def test_health(client: TestClient) -> None:
    assert client.get("/api/v1/health").json() == {"status": "ok", "database": "ok"}


def test_ingest_queues_and_dedupes(db: Session) -> None:
    assert run_fixture_ingest(db) == 3
    # The folder offers its files again; content-hash dedupe adds nothing.
    assert run_fixture_ingest(db) == 0
    statuses = {row.status for row in db.query(Invoice).all()}
    assert statuses == {"pending_review", "needs_attention"}


def test_missing_required_fields_become_needs_attention(db: Session) -> None:
    """Status follows required-field coverage: the full German invoice is
    ready; the English one lacks a recognised date; the scan lacks all."""
    run_fixture_ingest(db)
    missing = {
        row.supplier_suggested: (row.status, lifecycle.missing_fields(row))
        for row in db.query(Invoice).all()
    }
    assert missing == {
        "Musterveu GmbH": ("pending_review", []),
        "Licht & Ton Events KG": ("needs_attention", ["invoice_date"]),
        None: ("needs_attention", ["supplier", "invoice_date", "gross"]),
    }


def test_queue_lists_open_invoices_attention_first(
    client: TestClient, db: Session
) -> None:
    run_fixture_ingest(db)
    items = client.get("/api/v1/queue", headers=_auth()).json()["items"]
    assert [item["status"] for item in items] == [
        "needs_attention",
        "needs_attention",
        "pending_review",
    ]
    ready = items[-1]
    assert ready["missing_fields"] == []
    assert ready["suggestions"]["supplier"] == "Musterveu GmbH"
    assert ready["suggestions"]["gross"] == "1190.00"


def test_queue_and_detail_return_iso_date_suggestions(
    client: TestClient, db: Session
) -> None:
    run_fixture_ingest(db)
    items = client.get("/api/v1/queue", headers=_auth()).json()["items"]
    by_supplier = {item["suggestions"].get("supplier"): item for item in items}
    musterveu = by_supplier["Musterveu GmbH"]
    assert musterveu["suggestions"]["invoice_date"] == "2026-11-04"
    detail = client.get(f"/api/v1/queue/{musterveu['id']}", headers=_auth()).json()
    assert detail["suggestions"]["invoice_date"] == "2026-11-04"
    # The ASCII "Faelligkeitsdatum" label yields a due date too.
    assert musterveu["suggestions"]["due_date"] == "2026-11-19"
    # An ISO due date in the document comes back unchanged.
    assert by_supplier["Licht & Ton Events KG"]["suggestions"]["due_date"] == (
        "2026-11-16"
    )


def test_oversized_capture_is_rejected_before_storage(
    db: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("INVOICE_MAX_ATTACHMENT_BYTES", "10")
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(tmp_path))
    get_settings.cache_clear()

    assert ingest_file(db, _capture(b"x" * 11)) is False
    assert db.query(Invoice).count() == 0
    assert list(tmp_path.iterdir()) == []


def test_queue_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/queue").status_code == 401


def test_queue_rejects_unknown_bearer_token(client: TestClient) -> None:
    response = client.get(
        "/api/v1/queue", headers={"Authorization": "Bearer not-the-token"}
    )
    assert response.status_code == 401
    # Auth errors are not coded faults: the plain FastAPI body only.
    assert response.json() == {"detail": "Invalid internal service token"}


def test_legacy_review_tokens_are_ignored(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The per-user token path was removed; the old env var has no effect."""
    monkeypatch.setenv("INVOICE_REVIEW_TOKENS", '{"owner": "legacy-owner-token"}')
    get_settings.cache_clear()
    try:
        response = client.get(
            "/api/v1/queue",
            headers={"Authorization": "Bearer legacy-owner-token"},
        )
        assert response.status_code == 401
    finally:
        get_settings.cache_clear()


def test_production_refuses_development_internal_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INVOICE_ENVIRONMENT", "production")
    monkeypatch.setenv("INVOICE_INTERNAL_TOKEN", DEFAULT_INTERNAL_TOKEN)
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="development internal token"):
            create_app()
    finally:
        get_settings.cache_clear()


def test_production_accepts_unique_internal_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INVOICE_ENVIRONMENT", "production")
    monkeypatch.setenv("INVOICE_INTERNAL_TOKEN", "unique-production-token")
    get_settings.cache_clear()
    try:
        assert create_app().title == "Blue Velvet Invoice Service"
    finally:
        get_settings.cache_clear()


def test_empty_internal_token_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVOICE_ENVIRONMENT", "production")
    monkeypatch.setenv("INVOICE_INTERNAL_TOKEN", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="must not be empty"):
            create_app()
    finally:
        get_settings.cache_clear()


# The minimum a reviewer must supply before a row may be confirmed.
VALID_REVIEW = {
    "supplier": "Musterveu GmbH",
    "invoice_date": "2026-11-01",
    "gross": 1190.00,
}


def _first_queue_item(client: TestClient) -> dict:
    return client.get(
        "/api/v1/queue",
        headers={"Authorization": f"Bearer {get_settings().internal_token}"},
    ).json()["items"][0]


def test_facade_reviewer_header_marks_confirming_user(
    client: TestClient, db: Session
) -> None:
    """The backend facade sends the authenticated username; confirm records it."""
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers={
            "Authorization": f"Bearer {get_settings().internal_token}",
            "X-Reviewer": "owner",
        },
        json=VALID_REVIEW,
    )
    assert response.status_code == 200
    assert response.json()["reviewed_by"] == "owner"
    db.expire_all()
    assert db.get(Invoice, target["id"]).reviewed_by == "owner"


def test_internal_token_without_reviewer_header_is_backend(
    client: TestClient, db: Session
) -> None:
    """Scheduled/system actions carry no user identity and stay attributed."""
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers={"Authorization": f"Bearer {get_settings().internal_token}"},
        json=VALID_REVIEW,
    )
    assert response.json()["reviewed_by"] == "backend"


def test_reviewer_header_alone_does_not_authenticate(client: TestClient) -> None:
    assert (
        client.get("/api/v1/queue", headers={"X-Reviewer": "owner"}).status_code == 401
    )


def test_reviewer_header_is_trimmed_and_capped(client: TestClient, db: Session) -> None:
    """The forwarded name is normalised and fits `reviewed_by` (String(64))."""
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers={
            "Authorization": f"Bearer {get_settings().internal_token}",
            "X-Reviewer": f"  {'x' * 100}  ",
        },
        json=VALID_REVIEW,
    )
    assert response.json()["reviewed_by"] == "x" * MAX_REVIEWER_LENGTH


def test_review_flow_confirm_with_corrections(client: TestClient, db: Session) -> None:
    run_fixture_ingest(db)
    auth = {"Authorization": f"Bearer {get_settings().internal_token}"}
    items = client.get("/api/v1/queue", headers=auth).json()["items"]
    target = items[0]
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers={**auth, "X-Reviewer": "admin"},
        json={**VALID_REVIEW, "supplier": "Musterveru GmbH"},
    )
    assert response.json() == {
        "id": target["id"],
        "status": "confirmed",
        "reviewed_by": "admin",
    }
    assert client.get("/api/v1/queue", headers=auth).json()["count"] == len(items) - 1


def test_digest_lists_open_invoices_with_missing_fields(db: Session) -> None:
    run_fixture_ingest(db)
    body = build_digest(db)
    assert "3 item(s) need review" in body
    assert "Licht & Ton Events KG — missing invoice_date" in body
    assert "(unknown supplier) — missing supplier, invoice_date, gross" in body


def _age_file(path: Path, seconds: float) -> None:
    """Pretend the file has been untouched for `seconds` (settled capture)."""
    then = time.time() - seconds
    os.utime(path, (then, then))


def test_internal_import_requires_internal_token(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVOICE_INBOX_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        assert client.post("/api/v1/internal/invoices/import").status_code == 401
    finally:
        get_settings.cache_clear()


def test_internal_import_ingests_settled_inbox(
    client: TestClient, db: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Endpoint-level drop-folder flow: settled file → review row, and a
    second import is a content-hash no-op."""
    invoice_file = tmp_path / "2026-11-04-muster.txt"
    invoice_file.write_bytes(
        b"Musterveu GmbH\nRechnungs-Nr: 2026-118\nNetto: 1.000,00\nGesamt: 1.190,00\n"
    )
    _age_file(invoice_file, 7200.0)
    monkeypatch.setenv("INVOICE_INBOX_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        headers = {"Authorization": f"Bearer {get_settings().internal_token}"}
        assert client.post(
            "/api/v1/internal/invoices/import", headers=headers
        ).json() == {"new_invoices": 1}
        assert client.post(
            "/api/v1/internal/invoices/import", headers=headers
        ).json() == {"new_invoices": 0}
    finally:
        get_settings.cache_clear()
    assert db.query(Invoice).count() == 1


def test_internal_token_can_review(client: TestClient) -> None:
    """The facade holds only the internal token; it may review through the
    queue endpoints, with attribution supplied by `X-Reviewer`."""
    headers = {"Authorization": f"Bearer {get_settings().internal_token}"}
    assert client.get("/api/v1/queue", headers=headers).status_code == 200


def test_internal_original_requires_internal_token(client: TestClient) -> None:
    assert client.get("/api/v1/internal/invoices/1/original").status_code == 401


def test_internal_original_unknown_invoice(client: TestClient) -> None:
    headers = {"Authorization": f"Bearer {get_settings().internal_token}"}
    response = client.get("/api/v1/internal/invoices/9999/original", headers=headers)
    assert response.status_code == 404
    assert response.json() == {
        "detail": "Invoice not found",
        "code": "invoice_not_found",
    }


def test_internal_original_missing_file(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(mkdtemp()))
    get_settings.cache_clear()
    try:
        assert ingest_file(db, _capture(b"%PDF-1.5 handwritten test capture"))
        invoice = db.query(Invoice).one()
        attachment_path(get_settings().attachments_dir, invoice.content_hash).unlink()
        response = client.get(
            f"/api/v1/internal/invoices/{invoice.id}/original", headers=_auth()
        )
    finally:
        get_settings.cache_clear()
    assert response.status_code == 404
    assert response.json() == {
        "detail": "Original file not found",
        "code": "invoice_not_found",
    }


@pytest.mark.parametrize(
    ("content", "media_type"),
    [
        (b"%PDF-1.5 handwritten test capture", "application/pdf"),
        # Text captures (drop-folder fixtures) preview inline instead of
        # triggering a download.
        ("Lichtwerk GmbH\nGesamt: 1.190,00 €\n".encode(), "text/plain; charset=utf-8"),
        # Anything unrecognised stays an opaque download.
        (b"\x00\x01\x02\xff\xfe not a known format", "application/octet-stream"),
    ],
)
def test_internal_original_serves_stored_capture(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    content: bytes,
    media_type: str,
) -> None:
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(mkdtemp()))
    get_settings.cache_clear()
    try:
        assert ingest_file(db, _capture(content))
        invoice = db.query(Invoice).one()
        headers = {"Authorization": f"Bearer {get_settings().internal_token}"}
        response = client.get(
            f"/api/v1/internal/invoices/{invoice.id}/original", headers=headers
        )
        assert response.status_code == 200
        assert response.content == content
        assert response.headers["content-type"] == media_type
        assert response.headers["x-content-type-options"] == "nosniff"
    finally:
        get_settings.cache_clear()


def _auth() -> dict:
    return {"Authorization": f"Bearer {get_settings().internal_token}"}


def test_confirm_without_required_fields_is_422(
    client: TestClient, db: Session
) -> None:
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers=_auth(),
        json={"supplier": "   ", "gross": 10.0},
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Required before confirming: supplier, invoice_date",
        "code": "required_fields_missing",
    }


def test_confirm_with_iso_dates_stores_dates(client: TestClient, db: Session) -> None:
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers=_auth(),
        json={
            **VALID_REVIEW,
            "invoice_date": " 2026-11-04 ",
            "due_date": "2026-11-19",
        },
    )
    assert response.status_code == 200
    db.expire_all()
    invoice = db.get(Invoice, target["id"])
    assert invoice.invoice_date_final == dt.date(2026, 11, 4)
    assert invoice.due_date_final == dt.date(2026, 11, 19)


def test_confirm_treats_a_blank_due_date_as_absent(
    client: TestClient, db: Session
) -> None:
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers=_auth(),
        json={**VALID_REVIEW, "due_date": "  "},
    )
    assert response.status_code == 200
    db.expire_all()
    assert db.get(Invoice, target["id"]).due_date_final is None


@pytest.mark.parametrize(
    "dates",
    [
        {"invoice_date": "04.11.26"},
        {"invoice_date": "2026-02-30"},
        {"invoice_date": 20261104},
        {"invoice_date": "2026-11-04T00:00:00"},
        {"due_date": "31.02.2026"},
        {"due_date": "2026-11-4"},
    ],
)
def test_confirm_rejects_non_iso_dates(
    client: TestClient, db: Session, dates: dict
) -> None:
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    response = client.post(
        f"/api/v1/queue/{target['id']}/confirm",
        headers=_auth(),
        json={**VALID_REVIEW, **dates},
    )
    assert response.status_code == 422
    # Pydantic validation errors keep FastAPI's own body, with no code.
    assert "code" not in response.json()
    db.expire_all()
    assert db.get(Invoice, target["id"]).status != "confirmed"


def test_confirm_after_reject_is_409(client: TestClient, db: Session) -> None:
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    url = f"/api/v1/queue/{target['id']}"
    assert client.post(f"{url}/reject", headers=_auth()).json() == {
        "id": target["id"],
        "status": "rejected",
    }
    response = client.post(f"{url}/confirm", headers=_auth(), json=VALID_REVIEW)
    assert response.status_code == 409
    assert response.json() == {"detail": "Already rejected", "code": "already_decided"}


def test_confirmed_invoice_cannot_be_reviewed_again(
    client: TestClient, db: Session
) -> None:
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    url = f"/api/v1/queue/{target['id']}"
    assert client.post(f"{url}/confirm", headers=_auth(), json=VALID_REVIEW).is_success
    again = client.post(f"{url}/confirm", headers=_auth(), json=VALID_REVIEW)
    assert again.status_code == 409
    assert again.json() == {"detail": "Already confirmed", "code": "already_decided"}
    reject = client.post(f"{url}/reject", headers=_auth())
    assert reject.status_code == 409
    assert reject.json() == {
        "detail": "Already confirmed — ask the accountant to fix the sheet instead",
        "code": "already_decided",
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/queue/9999"),
        ("POST", "/api/v1/queue/9999/confirm"),
        ("POST", "/api/v1/queue/9999/reject"),
    ],
)
def test_unknown_invoice_is_404(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, headers=_auth(), json=VALID_REVIEW)
    assert response.status_code == 404
    assert response.json() == {
        "detail": "Invoice not found",
        "code": "invoice_not_found",
    }


def test_queue_ignores_status_parameter(client: TestClient, db: Session) -> None:
    """The queue lists open invoices only; an old `?status=` changes nothing."""
    run_fixture_ingest(db)
    target = _first_queue_item(client)
    client.post(
        f"/api/v1/queue/{target['id']}/confirm", headers=_auth(), json=VALID_REVIEW
    )
    body = client.get("/api/v1/queue?status=confirmed", headers=_auth()).json()
    assert body["count"] == 2
    assert {item["status"] for item in body["items"]} <= {
        "needs_attention",
        "pending_review",
    }


def test_one_failing_file_does_not_abort_the_run(
    db: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(tmp_path))
    get_settings.cache_clear()
    real_extract = pipeline.field_parser.extract_fields
    calls = {"count": 0}

    def flaky(text: str):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("boom")
        return real_extract(text)

    monkeypatch.setattr(pipeline.field_parser, "extract_fields", flaky)
    try:
        # First fixture fails, the other two still land.
        assert run_fixture_ingest(db) == 2
        # The folder still offers the failed file, so the next run retries it.
        assert run_fixture_ingest(db) == 1
    finally:
        get_settings.cache_clear()
    assert db.query(Invoice).count() == 3


def test_duplicate_is_skipped_before_pdf_parsing(
    db: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        capture = _capture(b"%PDF-1.5 handwritten test capture")
        assert ingest_file(db, capture) is True

        def no_parse(content: bytes) -> int:
            raise AssertionError("an already-ingested PDF must not be re-parsed")

        monkeypatch.setattr(pipeline.text_extractor, "pdf_page_count", no_parse)
        assert ingest_file(db, capture) is False
    finally:
        get_settings.cache_clear()


def test_concurrent_import_is_refused(client: TestClient) -> None:
    assert invoice_routes._import_lock.acquire(blocking=False)
    try:
        response = client.post("/api/v1/internal/invoices/import", headers=_auth())
    finally:
        invoice_routes._import_lock.release()
    assert response.status_code == 409
    assert response.json() == {
        "detail": "An import is already running",
        "code": "import_running",
    }
