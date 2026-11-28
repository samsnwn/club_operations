"""The Alembic chain upgrades, downgrades past the events revision, upgrades again."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic(database_url: str, *args: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
    )


def _tables(database_url: str) -> set[str]:
    engine = create_engine(database_url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_events_migration_round_trip(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'migrations.db'}"

    _alembic(database_url, "upgrade", "head")
    assert {"events", "activity_log"} <= _tables(database_url)

    _alembic(database_url, "downgrade", "5ea31f09edc2")
    tables = _tables(database_url)
    assert "events" not in tables
    assert "activity_log" not in tables
    assert "users" in tables

    _alembic(database_url, "upgrade", "head")
    assert {"events", "activity_log"} <= _tables(database_url)
