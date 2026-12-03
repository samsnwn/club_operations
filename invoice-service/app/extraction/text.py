"""Text-layer extraction from captured files.

PDFs with a text layer go through pypdf directly. Scanned PDFs are rendered
page by page with Poppler's pdftoppm first, because Tesseract does not read
PDFs. Photo/scan OCR via Tesseract covers about 50% of the volume (owner answer #3) — the
OCR node is kept behind `ocr_text()` so it can be swapped for a local vision
model later without touching the pipeline. Tesseract and Poppler are NOT
Python deps: the Docker image installs the system packages; without them,
scans simply yield no text.
"""

import io
import logging
import subprocess
from time import monotonic

from pypdf import PdfReader

log = logging.getLogger(__name__)

# Longest side of a rendered page: A4 at 300 dpi. A fixed size rather than a
# resolution, so a PDF declaring a huge page cannot exhaust memory.
_PAGE_PIXELS = 3508

# OCR time one scanned PDF may use (about 15 pages), so a long scan cannot
# hold the single import for hours. Checked between pages: a page already
# started may overrun it by its own timeouts.
SCAN_BUDGET_SECONDS = 180


def pdf_page_count(content: bytes) -> int | None:
    """Return the PDF page count, or None when the document is unreadable."""
    try:
        return len(PdfReader(io.BytesIO(content)).pages)
    except Exception:  # noqa: BLE001 — corrupt files must not break ingest
        return None


def pdf_text(content: bytes, max_pages: int | None = None) -> str:
    """Extract the embedded text layer (empty string when scanned-only)."""
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = reader.pages if max_pages is None else reader.pages[:max_pages]
        return "\n".join((page.extract_text() or "") for page in pages)
    except Exception:  # noqa: BLE001 — corrupt files must not break ingest
        return ""


def ocr_text(content: bytes) -> str:
    """Tesseract OCR for image inputs. Clean skip when the binary is missing
    (host dev without Tesseract installed)."""
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "deu+eng"],
            input=content,
            capture_output=True,
            check=False,
            timeout=120,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.decode("utf-8", errors="replace")


def scanned_pdf_text(content: bytes) -> str:
    """OCR every page of a PDF without a text layer. A page that cannot be
    rendered or read is left out, and so is every page after the time budget."""
    pages = range(1, (pdf_page_count(content) or 0) + 1)
    deadline = monotonic() + SCAN_BUDGET_SECONDS
    texts = []
    for page in pages:
        if monotonic() > deadline:
            log.warning(
                "Scanned PDF over its OCR time budget: stopped at page %d", page
            )
            break
        image = _render_page(content, page)
        text = "" if image is None else ocr_text(image)
        if not text.strip():
            log.warning("No text from page %d of a scanned PDF", page)
            continue
        texts.append(text)
    return "\n".join(texts)


def _render_page(content: bytes, page: int) -> bytes | None:
    """One page as PNG, or None when it cannot be rendered."""
    try:
        result = subprocess.run(
            [
                "pdftoppm",
                "-f",
                str(page),
                "-l",
                str(page),
                "-png",
                "-scale-to",
                str(_PAGE_PIXELS),
                "-",
            ],
            input=content,
            capture_output=True,
            check=False,
            timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 and result.stdout else None
