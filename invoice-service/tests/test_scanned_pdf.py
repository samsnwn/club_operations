# Scanned PDFs (no text layer): pages are rendered to images, then OCRed.
#
# The renderer and Tesseract are system packages that CI and host runs lack, so
# stand-in programs on PATH keep the real subprocess calls in the test. Like the
# real Tesseract, the stand-in refuses PDF input.

import io
import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import Base, SessionLocal, engine
from app.extraction import text
from app.ingestion.capture import CapturedFile
from app.ingestion.pipeline import ingest_file
from app.models.invoice import Invoice

FAKE_PDFTOPPM = """
import sys
args = sys.argv[1:]
page = args[args.index("-f") + 1]
if args[-1] != "-" or args[args.index("-l") + 1] != page or "-png" not in args:
    sys.exit(99)
if not sys.stdin.buffer.read().startswith(b"%PDF") or page in FAILING_PAGES:
    sys.exit(1)
sys.stdout.buffer.write(b"\\x89PNG page " + page.encode())
"""

FAKE_TESSERACT = """
import sys
image = sys.stdin.buffer.read()
if not image.startswith(b"\\x89PNG page "):
    sys.exit(1)
sys.stdout.buffer.write(PAGES[image.split()[-1].decode()].encode())
"""

# Deliberately fake club data (hard rule 4).
PAGES = {
    "1": "Muster Getränke GmbH\nRechnungsdatum: 04.11.2026\n",
    "2": "Gesamtbetrag: 119,00\n",
}


def _install(directory: Path, name: str, constants: str, body: str) -> None:
    program = directory / name
    program.write_text(f"#!{sys.executable}\n{constants}\n{body}", encoding="utf-8")
    program.chmod(0o755)


def _install_tools(directory: Path, failing_pages: set[str] | None = None) -> None:
    failing = sorted(failing_pages or ())
    _install(directory, "pdftoppm", f"FAILING_PAGES = {failing!r}", FAKE_PDFTOPPM)
    _install(directory, "tesseract", f"PAGES = {PAGES!r}", FAKE_TESSERACT)


def _scanned_pdf(pages: int) -> CapturedFile:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(595, 842)
    buffer = io.BytesIO()
    writer.write(buffer)
    return CapturedFile(source="test", filename="scan.pdf", content=buffer.getvalue())


@pytest.fixture(name="tools")
def tools_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """An empty directory that is the whole PATH."""
    directory = tmp_path / "bin"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(directory))
    return directory


@pytest.fixture(name="db")
def db_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Session:
    monkeypatch.setenv("INVOICE_ATTACHMENTS_DIR", str(tmp_path / "attachments"))
    get_settings.cache_clear()
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        Base.metadata.drop_all(engine)
        get_settings.cache_clear()


def test_scanned_pdf_gets_suggestions_from_every_page(db: Session, tools: Path) -> None:
    _install_tools(tools)

    assert ingest_file(db, _scanned_pdf(pages=2)) is True

    invoice = db.query(Invoice).one()
    assert invoice.supplier_suggested == "Muster Getränke GmbH"
    assert str(invoice.invoice_date_suggested) == "2026-11-04"
    assert str(invoice.gross_suggested) == "119.00"
    assert invoice.status == "pending_review"


def test_unrenderable_page_does_not_lose_the_others(db: Session, tools: Path) -> None:
    _install_tools(tools, failing_pages={"1"})

    assert ingest_file(db, _scanned_pdf(pages=2)) is True

    invoice = db.query(Invoice).one()
    assert str(invoice.gross_suggested) == "119.00"
    assert invoice.status == "needs_attention"


def test_scanned_pdf_without_the_tools_needs_attention(
    db: Session, tools: Path
) -> None:
    assert ingest_file(db, _scanned_pdf(pages=1)) is True

    invoice = db.query(Invoice).one()
    assert invoice.extracted_text is None
    assert invoice.status == "needs_attention"


def test_long_scan_stops_reading_pages_after_its_time_budget(
    db: Session, tools: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_tools(tools)
    clock = iter(range(0, 10_000, 100))  # each reading of the clock is 100 s later
    monkeypatch.setattr(text, "monotonic", lambda: next(clock))
    monkeypatch.setattr(text, "SCAN_BUDGET_SECONDS", 150)

    assert ingest_file(db, _scanned_pdf(pages=2)) is True

    invoice = db.query(Invoice).one()
    assert invoice.supplier_suggested == "Muster Getränke GmbH"
    assert invoice.gross_suggested is None  # page 2 was never read
    assert invoice.status == "needs_attention"
