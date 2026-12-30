"""The booked-on date: the day the client made the booking, set and corrected through the appointment service."""
from datetime import date, datetime, timedelta

import pytest

from app.api.models.appointment_model import AppointmentCreate, AppointmentRead, AppointmentUpdate
from app.domain.appointment.errors.appointment_error import AppointmentError, InvalidBookedOn, InvalidPackagePrice
from app.domain.core.paris_time import paris_today
from tests.services import appointment_service


def _new(world, **values):
    defaults = dict(
        business_id=world.business.id, member_id=world.photographer.id, package_id=None, package_price_id=None,
        client_first_name="Ada", client_last_name="Byron", client_phone=None, client_email=None,
        appointment_date=datetime(2026, 6, 1, 10), price_at_booking=200, deposit_amount=50, remaining_amount=150,
        commission_percent_at_booking=None, commission_amount_at_booking=None)
    defaults.update(values)
    return AppointmentCreate(**defaults)


@pytest.fixture
def create(db_session, world, as_user):
    def run(**values):
        created = appointment_service(db_session).create_appointment_by_business_member(
            _new(world, **values), as_user(world.owner))
        return AppointmentRead.model_validate(created)
    return run


@pytest.fixture
def listed(db_session, world, as_user):
    return lambda: appointment_service(db_session).get_appointments_by_business(world.business.id, as_user(world.owner))


@pytest.fixture
def update(db_session, world, as_user):
    def run(appointment, by, **values):
        updated = appointment_service(db_session).update_single_appointment(
            world.business.id, appointment.id, AppointmentUpdate(**values), as_user(by))
        return AppointmentRead.model_validate(updated)
    return run


class TestCreating:
    def test_the_chosen_date_is_kept_and_created_at_stays_the_entry_time(self, create):
        created = create(booked_on=date(2026, 2, 3))

        assert created.booked_on == date(2026, 2, 3)
        assert abs(created.created_at - datetime.now()) < timedelta(days=1)

    def test_without_a_date_it_is_today_in_paris(self, create):
        assert create().booked_on == paris_today()

    def test_a_date_after_today_is_refused_and_nothing_is_saved(self, create, listed):
        with pytest.raises(InvalidBookedOn):
            create(booked_on=paris_today() + timedelta(days=1))

        assert listed() == []

    def test_a_date_later_than_the_session_is_accepted(self, create):
        created = create(booked_on=date(2026, 7, 1), appointment_date=datetime(2026, 6, 1, 10))

        assert created.booked_on == date(2026, 7, 1)


class TestEditing:
    @pytest.fixture
    def saved(self, world):
        return world.booking(booked_on=date(2026, 3, 1), commision_amount_at_booking=80)

    def test_the_owner_changes_the_date_and_no_amount_moves(self, update, world, saved):
        result = update(saved, world.owner, booked_on=date(2025, 1, 5))

        assert result.booked_on == date(2025, 1, 5)
        assert (result.price_at_booking, result.deposit_amount, result.commission_amount_at_booking) == (200, 50, 80)

    def test_an_admin_can_change_it(self, update, world, saved):
        admin = world.member("Adam Admin", role="admin")

        assert update(saved, admin, booked_on=date(2026, 2, 1)).booked_on == date(2026, 2, 1)

    def test_an_update_without_it_leaves_it(self, update, world, saved):
        assert update(saved, world.owner, appointment_note="hello").booked_on == date(2026, 3, 1)

    def test_a_future_date_is_refused(self, update, world, saved):
        with pytest.raises(InvalidBookedOn):
            update(saved, world.owner, booked_on=paris_today() + timedelta(days=1))

    def test_a_photographer_cannot_send_it(self, update, world, saved):
        with pytest.raises(AppointmentError):
            update(saved, world.photographer, booked_on=date(2026, 2, 1), appointment_note="hello")

        unchanged = update(saved, world.owner)
        assert (unchanged.booked_on, unchanged.appointment_note) == (date(2026, 3, 1), None)

    def test_a_photographer_still_updates_their_appointment_without_it(self, update, world, saved):
        result = update(saved, world.photographer, appointment_note="hello")

        assert (result.appointment_note, result.booked_on) == ("hello", date(2026, 3, 1))


class TestThePackagePrice:
    @pytest.fixture
    def gold(self, world):
        return world.package("Gold")

    def test_an_older_price_of_the_package_is_accepted(self, create, world, gold):
        old = world.package_price(gold, 200)
        world.package_price(gold, 250, since=datetime(2026, 5, 1))

        created = create(package_id=gold.id, package_price_id=old.id, booked_on=date(2026, 6, 1))

        assert created.package_price_id == old.id

    @pytest.mark.parametrize("wrong", ["another package", "unknown", "no package"])
    def test_a_price_that_is_not_the_packages_is_refused_and_nothing_is_saved(
            self, wrong, create, world, gold, listed):
        own = world.package_price(gold, 200)
        other = world.package_price(world.package("Silver"), 100)
        package_id, price_id = {
            "another package": (gold.id, other.id), "unknown": (gold.id, 999999), "no package": (None, own.id),
        }[wrong]

        with pytest.raises(InvalidPackagePrice):
            create(package_id=package_id, package_price_id=price_id)

        assert listed() == []


class TestThePackageCommission:
    """Manual bookings and reassignments read the Commission version of the booked-on date."""

    @pytest.fixture
    def gold(self, world):
        package = world.package("Gold", price=200)
        world.commission(world.photographer, package, 20, since=datetime(2026, 1, 1))
        world.commission(world.photographer, package, 90, since=datetime(2026, 5, 1))
        return package

    def _price_of(self, db_session, package):
        return appointment_service(db_session).package_price_repo.get_price_history(package.id)[0].id

    def test_a_backdated_booking(self, create, db_session, gold):
        created = create(package_id=gold.id, package_price_id=self._price_of(db_session, gold),
                         booked_on=date(2026, 3, 1))

        assert created.commission_amount_at_booking == 20

    def test_a_reassignment_that_also_corrects_the_date(self, update, world, gold):
        saved = world.booking(gold, member_id=None, status="needs_assignment", booked_on=date(2026, 6, 1))

        result = update(saved, world.owner, member_id=world.photographer.id, booked_on=date(2026, 3, 1))

        assert result.commission_amount_at_booking == 20
