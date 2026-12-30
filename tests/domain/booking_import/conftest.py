"""Sheet rows handed straight to the "import rows" function, on the real test database."""
from datetime import datetime

import pytest

from app.Dependency.booking_import import booking_import_service
from app.domain.booking_import.models import SheetRow
from app.domain.user.models.user import User
from tests.services import appointment_service

NOW = datetime(2026, 10, 1, 12)


def row(**values):
    defaults = dict(
        sheet_id=1, submission_date=datetime(2026, 3, 1, 9), appointment_date=datetime(2026, 4, 1, 10),
        addons=None, photographer="Paula Photo", client_first_name="Ada", client_last_name="Byron",
        client_email="ada@x.com", client_phone="+33 600", package="A - 30 MINUTES", price=180.0,
        photographer_share=130.0, owner_share=50.0, duration=30.0, deposit=50.0, referral_source="Instagram")
    defaults.update(values)
    return SheetRow(**defaults)


@pytest.fixture
def package(world):
    return world.package("A - 30 MINUTES", price=200, deposit=40, duration=30)


@pytest.fixture
def run(db_session, world, package):
    """run(*rows, commit=True) -> ImportReport"""
    def import_rows(*rows, commit=True):
        return booking_import_service(db_session, clock=lambda: NOW).import_rows(
            world.business.id,
            {"Paula Photo": world.photographer.id, "Olivia Owner": world.owner.id},
            list(rows), commit=commit)
    return import_rows


@pytest.fixture
def saved(db_session, world):
    """The business's appointments as the app reads them, oldest shoot first."""
    def read():
        owner = User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")
        found = appointment_service(db_session).get_appointments_by_business(world.business.id, owner)
        return sorted(found, key=lambda a: (a.appointment_date, a.id))
    return read
