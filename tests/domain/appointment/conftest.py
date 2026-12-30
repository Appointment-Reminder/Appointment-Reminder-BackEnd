"""Appointment Correction through the appointment service, on the real test database."""
from datetime import date, datetime

import pytest

from app.domain.user.models.user import User
from tests.services import appointment_service


def _user(member):
    return User(id=member.user_id, email="u@x.com", name="u", hashed_password="x")


@pytest.fixture
def as_user():
    return _user


@pytest.fixture
def correct(db_session, world):
    """correct(appointment, by=member, **fields) -> the corrected appointment, as read back."""
    from app.domain.appointment.models.appointment_correction import AppointmentCorrection

    def run(appointment, by=None, **fields):
        service = appointment_service(db_session)
        appointment_id = appointment.id
        service.correct(world.business.id, appointment_id, AppointmentCorrection(**fields), _user(by or world.owner))
        return service.get_single_appointment(world.business.id, appointment_id, _user(world.owner))
    return run


@pytest.fixture
def read(db_session, world):
    def one(appointment):
        return appointment_service(db_session).get_single_appointment(
            world.business.id, appointment.id, _user(world.owner))
    return one


@pytest.fixture
def add_line(db_session, world):
    """Book an Add-on line directly, with chosen frozen values."""
    from app.adapters.sql_model_adapter.addon.models.appointment_addon import AppointmentAddon

    def save(appointment, addon, price, quantity=1, unit_price=40, commission=None, percent=None):
        total = unit_price * quantity
        line_commission = None
        if percent is not None:
            line_commission = total * percent / 100
        elif commission is not None:
            line_commission = commission * quantity
        world.save(AppointmentAddon(
            appointment_id=appointment.id, addon_id=addon.id, addon_price_id=price.id, quantity=quantity,
            unit_price=unit_price, unit_commission_amount=commission, unit_commission_percent=percent,
            price_total=total, commission_total=line_commission))
        appointment.price_at_booking += total
        appointment.remaining_amount += total
        appointment.commision_amount_at_booking = (appointment.commision_amount_at_booking or 0) + (
            line_commission or 0)
        world.save(appointment)
    return save


@pytest.fixture
def gold(world):
    package = world.package("Gold", price=200, deposit=50, duration=60)
    world.commission(world.photographer, package, 80)
    return package


@pytest.fixture
def booked(world, gold):
    """A completed booking: Package 200 (deposit 50), commission 80 for the photographer."""
    return world.booking(gold, status="completed", commision_amount_at_booking=80,
                         commission_percent_at_booking=40, booked_on=date(2026, 3, 1))
