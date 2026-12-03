# Field extraction: suggestions must always fit what confirm accepts.

import pytest

from app.extraction.fields import extract_fields


def test_largest_amount_that_fits_is_matched_as_raw_text() -> None:
    suggestions = extract_fields("Gesamt: 9999.999.999,99\n")
    assert suggestions["gross"] == "9999.999.999,99"


def test_amount_too_long_for_confirm_is_not_suggested() -> None:
    """OCR noise must not pre-fill a value the confirm endpoint rejects."""
    assert "gross" not in extract_fields("Gesamt: 1.234.567.890.123,45\n")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Fälligkeitsdatum: 19.11.2026\n", "19.11.2026"),
        ("Faelligkeitsdatum: 19.11.2026\n", "19.11.2026"),
        ("Fällig: 19.11.2026\n", "19.11.2026"),
        ("faellig 19.11.2026\n", "19.11.2026"),
        ("Fälligkeitsdatum: 2026-11-19\n", "2026-11-19"),
    ],
)
def test_german_due_date_spellings_are_matched(text: str, expected: str) -> None:
    assert extract_fields(text)["due_date"] == expected


@pytest.mark.parametrize(
    "text",
    [
        "Nettobetrag: 100,00\nGesamtbetrag: 119,00\n",
        "Netto-Betrag: 100,00\nGesamtbetrag: 119,00\n",
        "Netto Betrag: 100,00\nGesamtbetrag: 119,00\n",
        "Steuerbetrag: 19,00\nRechnungsbetrag: 119,00\n",
        "MwSt.- Betrag 19,00\nRechnungsbetrag: 119,00\n",
        "MwSt.-Betrag: 19,00\nRechnungsbetrag: 119,00\n",
        "MwSt Betrag 19,00\nRechnungsbetrag: 119,00\n",
        "USt-Betrag: 19,00\nRechnungsbetrag: 119,00\n",
    ],
)
def test_net_and_tax_amounts_are_not_suggested_as_gross(text: str) -> None:
    assert extract_fields(text)["gross"] == "119,00"


def test_net_amount_alone_suggests_no_gross() -> None:
    """A missing gross sends the invoice to needs attention; a wrong one hides."""
    assert "gross" not in extract_fields("Nettobetrag: 100,00\n")


@pytest.mark.parametrize(
    "text",
    [
        "Rechnungsnummer: FAKE-123\n",
        "Rechnungs-Nr.: FAKE-123\n",
        "Rechnungsnr. FAKE-123\n",
        "Rechnung Nr. FAKE-123\n",
    ],
)
def test_german_invoice_number_spellings_are_matched(text: str) -> None:
    assert extract_fields(text)["invoice_number"] == "FAKE-123"


def test_next_column_heading_is_not_an_invoice_number() -> None:
    text = "Rechnungsnummer Rechnungsdatum\nFAKE-123 04.11.2026\n"
    assert "invoice_number" not in extract_fields(text)
