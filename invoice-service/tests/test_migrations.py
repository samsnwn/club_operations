"""The Alembic chain upgrades a fresh database and converts invoice dates."""

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa

SERVICE_DIR = Path(__file__).resolve().parent.parent
BEFORE_DATES = "2f6a8c4e1b7d"

# Deliberately fake invoice data (hard rule 4).
COLUMNS = (
    "id",
    "status",
    "supplier_suggested",
    "gross_suggested",
    "invoice_date_suggested",
    "due_date_suggested",
    "invoice_date_final",
    "due_date_final",
)
DATES = sa.table(
    "invoices",
    sa.column("id", sa.Integer()),
    *(
        sa.column(name, sa.Date())
        for name in (
            "invoice_date_suggested",
            "due_date_suggested",
            "invoice_date_final",
            "due_date_final",
        )
    ),
)


def _alembic(database_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=SERVICE_DIR,
        env={**os.environ, "INVOICE_DATABASE_URL": database_url},
        check=True,
        capture_output=True,
        text=True,
    )


def _execute(database_url: str, sql: str) -> list[sa.Row]:
    engine = sa.create_engine(database_url)
    try:
        with engine.begin() as connection:
            result = connection.execute(sa.text(sql))
            return result.all() if result.returns_rows else []
    finally:
        engine.dispose()


def _insert(database_url: str, *rows: tuple) -> None:
    for number, row in enumerate(rows):
        values = ", ".join("NULL" if value is None else f"'{value}'" for value in row)
        _execute(
            database_url,
            "INSERT INTO invoices (source, content_hash, created_at, "
            f"{', '.join(COLUMNS)}) VALUES "
            f"('test', '{number:064x}', '2026-11-01 00:00:00', {values})",
        )


def _revision(database_url: str) -> str:
    return _execute(database_url, "SELECT version_num FROM alembic_version")[0][0]


def _database_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'migrations.db'}"


def test_upgrade_head_on_fresh_database(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    _alembic(database_url, "upgrade", "head")
    columns = {
        column["name"]: column["type"]
        for column in sa.inspect(sa.create_engine(database_url)).get_columns("invoices")
    }
    assert isinstance(columns["invoice_date_suggested"], sa.Date)
    assert isinstance(columns["due_date_final"], sa.Date)


def test_upgrade_converts_dates_and_retriages(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    _alembic(database_url, "upgrade", BEFORE_DATES)
    _insert(
        database_url,
        # Open and complete: German and ISO suggestions convert.
        (1, "pending_review", "Musterveu GmbH", "1190", "04.11.2026", "2026-11-19")
        + (None, None),
        # Open: the invoice date won't parse, so it needs attention now.
        (2, "pending_review", "Licht & Ton", "10", "31.02.2026", "4/11/26")
        + (None, None),
        # Confirmed with German and ISO finals.
        (3, "confirmed", "Musterveu GmbH", "1190", "4. 11. 26", None)
        + ("04.11.26", "2026-11-19"),
        # Rejected: an unparseable final is dropped, the status stays.
        (4, "rejected", None, None, None, None, "soon", None),
    )

    _alembic(database_url, "upgrade", "head")

    engine = sa.create_engine(database_url)
    try:
        with engine.connect() as connection:
            dates = {
                row.id: tuple(row[1:])
                for row in connection.execute(sa.select(DATES).order_by(DATES.c.id))
            }
    finally:
        engine.dispose()
    november = dt.date(2026, 11, 4)
    due = dt.date(2026, 11, 19)
    assert dates == {
        1: (november, due, None, None),
        2: (None, None, None, None),
        3: (november, None, november, due),
        4: (None, None, None, None),
    }
    raw = _execute(
        database_url,
        "SELECT invoice_date_final, typeof(invoice_date_final) FROM invoices "
        "WHERE id = 3",
    )
    assert tuple(raw[0]) == ("2026-11-04", "text")
    statuses = _execute(database_url, "SELECT id, status FROM invoices ORDER BY id")
    assert [tuple(row) for row in statuses] == [
        (1, "pending_review"),
        (2, "needs_attention"),
        (3, "confirmed"),
        (4, "rejected"),
    ]
    confirmed = _execute(
        database_url,
        "SELECT supplier_suggested, gross_suggested FROM invoices WHERE id = 3",
    )
    assert tuple(confirmed[0]) == ("Musterveu GmbH", 1190)


def test_upgrade_aborts_on_unparseable_confirmed_final(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    _alembic(database_url, "upgrade", BEFORE_DATES)
    _insert(
        database_url,
        (4711, "confirmed", "Musterveu GmbH", "1190", "04.11.2026", None)
        + ("early November", None),
    )

    with pytest.raises(subprocess.CalledProcessError) as failed:
        _alembic(database_url, "upgrade", "head")

    assert "Invoice 4711" in failed.value.stdout + failed.value.stderr
    assert _revision(database_url) == BEFORE_DATES
    row = _execute(
        database_url,
        "SELECT invoice_date_suggested, invoice_date_final FROM invoices",
    )
    assert tuple(row[0]) == ("04.11.2026", "early November")


def test_downgrade_keeps_iso_text(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    _alembic(database_url, "upgrade", BEFORE_DATES)
    _insert(
        database_url,
        (1, "confirmed", "Musterveu GmbH", "1190", "04.11.2026", None)
        + ("04.11.26", "2026-11-19"),
    )
    _alembic(database_url, "upgrade", "head")

    _alembic(database_url, "downgrade", BEFORE_DATES)

    assert _revision(database_url) == BEFORE_DATES
    row = _execute(
        database_url,
        "SELECT invoice_date_suggested, due_date_suggested, invoice_date_final, "
        "due_date_final, typeof(invoice_date_final) FROM invoices",
    )
    assert tuple(row[0]) == ("2026-11-04", None, "2026-11-04", "2026-11-19", "text")
