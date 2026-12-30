"""The booked_on migration, run for real on Postgres in a throwaway schema."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

MIGRATION = Path(__file__).parents[2] / "alembic" / "versions" / "a1c0de000008_add_booked_on.py"


@pytest.fixture(scope="module")
def migration():
    spec = importlib.util.spec_from_file_location("add_booked_on", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("column_type, entered, booked_on", [
    # the hosted columns are timestamptz: 23:30 UTC is already the next day in Paris
    ("timestamptz", "2026-03-01 23:30:00+00", date(2026, 3, 2)),
    ("timestamptz", "2026-07-01 21:59:00+00", date(2026, 7, 1)),
    # a naive timestamp is already Paris time
    ("timestamp", "2026-03-01 23:30:00", date(2026, 3, 1)),
])
def test_existing_appointments_get_the_paris_date_they_were_entered(
        db_session, migration, column_type, entered, booked_on):
    conn = db_session.connection()
    conn.execute(text("CREATE SCHEMA booked_on_migration"))
    conn.execute(text("SET LOCAL search_path TO booked_on_migration"))
    conn.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    conn.execute(text(f"CREATE TABLE appointments (id INTEGER PRIMARY KEY, created_at {column_type} NOT NULL)"))
    conn.execute(text(f"INSERT INTO appointments VALUES (1, '{entered}')"))

    with Operations.context(MigrationContext.configure(conn)):
        migration.upgrade()

    assert conn.execute(text("SELECT booked_on FROM appointments")).scalar_one() == booked_on
    nullable = conn.execute(text(
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'booked_on_migration' AND column_name = 'booked_on'")).scalar_one()
    assert nullable == "NO"

    with Operations.context(MigrationContext.configure(conn)):
        migration.downgrade()
