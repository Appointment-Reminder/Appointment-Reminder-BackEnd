# tests/conftest.py
import pytest
from dotenv import load_dotenv
from sqlalchemy import DateTime, create_engine, text
from sqlmodel import SQLModel, Session

from tests.world import World

from app.adapters.sql_model_adapter import *  # noqa — registers all table models with SQLModel.metadata
import os

# Explicitly import every SQLModel table so metadata is fully populated
# before create_all runs. The package __init__.py files are empty, so
# nothing gets registered unless imported directly here.
from app.adapters.sql_model_adapter.user.models.user import User
from app.adapters.sql_model_adapter.business.models.business import Business
from app.adapters.sql_model_adapter.business.models.business_member import BusinessMember
from app.adapters.sql_model_adapter.business.models.member_commission import MemberCommission
from app.adapters.sql_model_adapter.package.models.package import Package
from app.adapters.sql_model_adapter.package.models.package_category import PackageCategory
from app.adapters.sql_model_adapter.package.models.package_price import PackagePrice
from app.adapters.sql_model_adapter.addon.models.addon import Addon
from app.adapters.sql_model_adapter.addon.models.addon_price import AddonPrice
from app.adapters.sql_model_adapter.addon.models.addon_commission import AddonCommission
from app.adapters.sql_model_adapter.addon.models.appointment_addon import AppointmentAddon
from app.adapters.sql_model_adapter.addon.models.unresolved_addon import UnresolvedAddon
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment
from app.adapters.sql_model_adapter.jotform.models.jotform import (
    JotformCredential, JotformForm, JotformFormAssignment,
)
from app.adapters.sql_model_adapter.jotform.models.jotform_field_mapping import JotformFieldMapping


load_dotenv(dotenv_path=".env.test", override=True)
TEST_DB_URL = (
    f"postgresql+psycopg://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}"
    f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
)


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(TEST_DB_URL, echo=False, future=True)
    SQLModel.metadata.create_all(eng)
    yield eng
    SQLModel.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def db_session(engine):
    connection = engine.connect()
    transaction = connection.begin()
    # commits and rollbacks inside a test act on savepoints, never on the outer transaction
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def world(db_session):
    return World(db_session)


@pytest.fixture
def hosted_timestamps(db_session):
    """Give the date columns the type the migrated database has (`timestamptz`), until the test rolls back."""
    db_session.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    for table in SQLModel.metadata.sorted_tables:
        for column in table.columns:
            if isinstance(column.type, DateTime):
                db_session.execute(text(
                    f'ALTER TABLE "{table.name}" ALTER COLUMN "{column.name}" TYPE timestamptz'))
