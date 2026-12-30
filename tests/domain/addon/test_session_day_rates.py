"""An Add-on takes the price and Commission of the session day, however it gets onto the appointment."""
from datetime import date, datetime
from unittest.mock import Mock

import pytest

from app.adapters.sql_model_adapter.addon.models.unresolved_addon import UnresolvedAddon
from app.api.models.appointment_model import AppointmentUpdate
from app.domain.appointment.models.appointment_correction import AddonLineCorrection, AppointmentCorrection
from app.domain.user.models.user import User
from tests.services import appointment_addon_service, appointment_service, webhook_service

SESSION = datetime(2026, 6, 1, 10)
BEFORE, ON_THE_DAY, AFTER = datetime(2026, 1, 1), datetime(2026, 6, 1, 18), datetime(2026, 6, 2)


def _user(member):
    return User(id=member.user_id, email="u@x.com", name="u", hashed_password="x")


def _values(appointment):
    [line] = appointment.addons
    return line.unit_price, line.commission_total


@pytest.fixture
def album(world):
    """40 until the session day, 60 from that evening, 90 from the next day; the Commission follows: 4, 6, 9."""
    addon = world.addon("Album", price=40, since=BEFORE)
    for since, price, commission in ((ON_THE_DAY, 60, 6), (AFTER, 90, 9)):
        world.addon_price(addon, price, since)
        world.addon_commission(world.photographer, addon, commission, since=since)
    world.addon_commission(world.photographer, addon, 4, since=BEFORE)
    return addon


@pytest.fixture
def booked(world):
    return world.booking(appointment_date=SESSION, booked_on=date(2026, 3, 1))


@pytest.fixture
def addons(db_session):
    return appointment_addon_service(db_session)


def test_a_manual_add(addons, world, booked, album):
    result = addons.add_addon(world.business.id, booked.id, album.id, 1, _user(world.owner))

    assert _values(result) == (60, 6)


def test_replacing_the_set(addons, world, booked, album):
    result = addons.replace_addons(world.business.id, booked.id, [(album.id, 1)], _user(world.owner))

    assert _values(result) == (60, 6)


def test_resolving_an_unresolved_addon(addons, world, booked, album):
    pending = world.save(UnresolvedAddon(appointment_id=booked.id, raw_label="an album"))

    result = addons.resolve_unresolved_addon(world.business.id, booked.id, pending.id, album.id, _user(world.owner))

    assert _values(result) == (60, 6)


def test_a_session_before_every_version_takes_the_earliest_ones(addons, world, album):
    early = world.booking(appointment_date=datetime(2025, 6, 1, 10))

    result = addons.add_addon(world.business.id, early.id, album.id, 1, _user(world.owner))

    assert _values(result) == (40, 4)


def test_a_jotform_submission(db_session, world, album):
    world.package("Gold", price=300, deposit=60)
    jotform_service = Mock()
    jotform_service.resolve_submission.return_value = {
        "package": "Gold", "add_ons": ["Album"], "appointment_date": "2026-06-01 10:00"}
    form = world.jotform_form(world.photographer)

    created = webhook_service(db_session, jotform_service).process_submission(form.webhook_token, {})

    assert _values(created) == (60, 6)


def test_a_correction_adding_a_line(db_session, world, booked, album):
    result = appointment_service(db_session).correct(
        world.business.id, booked.id, AppointmentCorrection(addons=[AddonLineCorrection(album.id)]),
        _user(world.owner))

    assert _values(result) == (60, 6)


@pytest.mark.parametrize("path", ["assignment", "correction"])
def test_the_commission_on_a_member_change(path, db_session, addons, world, booked, album):
    addons.add_addon(world.business.id, booked.id, album.id, 1, _user(world.owner))
    second = world.member("Sam Second")
    world.addon_commission(second, album, 2, since=BEFORE)
    world.addon_commission(second, album, 3, since=ON_THE_DAY)
    world.addon_commission(second, album, 5, since=AFTER)
    service = appointment_service(db_session)

    if path == "assignment":
        result = service.update_single_appointment(
            world.business.id, booked.id, AppointmentUpdate(member_id=second.id), _user(world.owner))
    else:
        result = service.correct(
            world.business.id, booked.id, AppointmentCorrection(member_id=second.id), _user(world.owner))

    assert _values(result) == (60, 3)


def test_assigning_while_moving_the_session_uses_the_new_day(db_session, addons, world, album):
    unassigned = world.booking(appointment_date=SESSION, member_id=None, status="needs_assignment")
    addons.add_addon(world.business.id, unassigned.id, album.id, 1, _user(world.owner))

    result = appointment_service(db_session).update_single_appointment(
        world.business.id, unassigned.id,
        AppointmentUpdate(member_id=world.photographer.id, appointment_date=datetime(2026, 7, 1, 10)),
        _user(world.owner))

    # the price was frozen on the old day; the Commission is taken now, for the new day
    assert _values(result) == (60, 9)


def test_moving_the_session_or_editing_the_price_list_changes_no_stored_line(
        db_session, addons, world, booked, album):
    addons.add_addon(world.business.id, booked.id, album.id, 1, _user(world.owner))
    world.addon_price(album, 500, datetime(2026, 5, 1))

    result = appointment_service(db_session).update_single_appointment(
        world.business.id, booked.id, AppointmentUpdate(appointment_date=datetime(2026, 7, 1, 10)),
        _user(world.owner))

    assert _values(result) == (60, 6)
