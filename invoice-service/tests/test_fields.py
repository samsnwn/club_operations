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
