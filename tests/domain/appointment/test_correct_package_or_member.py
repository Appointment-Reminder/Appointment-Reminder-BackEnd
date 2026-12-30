"""Appointment Correction of the Package or member: Package rates of the booked-on date, Add-on rates of the session day."""
from datetime import date, datetime

import pytest

from app.domain.appointment.errors.appointment_error import AppointmentError
from tests.world import World

BEFORE, AFTER = datetime(2026, 1, 1), datetime(2026, 5, 1)  # the booking of `booked` was made on 2026-03-01


def _amounts(a):
    return (a.price_at_booking, a.deposit_amount, a.remaining_amount, a.commission_amount_at_booking,
            a.commission_percent_at_booking)


@pytest.fixture
def platinum(world):
    """Another Package whose price and rate changed after the booking."""
    package = world.package("Platinum", price=400, deposit=80, duration=120, since=BEFORE)
    world.package_price(package, 999, since=AFTER)
    world.commission(world.photographer, package, 50, percent=True, since=BEFORE)
    world.commission(world.photographer, package, 90, percent=True, since=AFTER)
    return package


@pytest.fixture
def second(world):
    return world.member("Pierre Second")


@pytest.fixture
def album(world, booked, add_line):
    """An Album line on the booking: 40, of which 15 for the photographer."""
    addon = world.addon("Album", price=40)
    add_line(booked, addon, world.addon_price(addon, 40), commission=15)
    return addon


def test_a_new_package_takes_the_amounts_and_rate_of_the_booking_date(correct, platinum, album, booked):
    old_price_id = booked.package_price_id

    corrected = correct(booked, package_id=platinum.id)

    assert corrected.package_id == platinum.id
    assert _amounts(corrected) == (440, 80, 360, 215, 50)
    assert corrected.package_price_id is not None and corrected.package_price_id != old_price_id
    assert [(l.price_total, l.commission_total) for l in corrected.addons] == [(40, 15)]
    assert corrected.appointment_duration == 120
    assert corrected.status == "completed"


def test_a_package_priced_only_after_the_booking_takes_its_earliest_price(correct, world, booked):
    later = world.package("Later", price=500, deposit=100, since=AFTER)
    world.package_price(later, 600, since=datetime(2026, 6, 1))

    corrected = correct(booked, package_id=later.id)

    assert _amounts(corrected) == (500, 100, 400, 0, None)


def test_a_new_member_recalculates_the_commissions_but_not_the_prices(correct, world, gold, booked, album, second):
    world.commission(second, gold, 30, since=BEFORE)
    world.addon_commission(second, album, 5, since=BEFORE)
    world.addon_commission(second, album, 25, since=AFTER)

    corrected = correct(booked, member_id=second.id)

    assert corrected.member_id == second.id
    assert _amounts(corrected) == (240, 50, 190, 55, None)
    assert [(l.unit_commission_amount, l.commission_total) for l in corrected.addons] == [(25, 25)]


def test_a_member_rated_only_later_takes_the_earliest_rate(correct, world, booked, second, platinum):
    world.commission(second, platinum, 70, since=AFTER)
    world.commission(second, platinum, 75, since=datetime(2026, 6, 1))

    corrected = correct(booked, package_id=platinum.id, member_id=second.id)

    assert corrected.commission_amount_at_booking == 70


def test_a_member_without_any_rate_earns_nothing(correct, booked, album, second):
    corrected = correct(booked, member_id=second.id)

    assert corrected.commission_amount_at_booking == 0
    assert [l.commission_total for l in corrected.addons] == [0]


def test_typed_amounts_override_the_calculation(correct, platinum, album, booked):
    corrected = correct(booked, package_id=platinum.id, total_price=350, deposit_amount=20, commission_amount=111)

    assert _amounts(corrected) == (350, 20, 330, 111, None)


def test_a_percentage_applies_to_the_package_part_of_a_typed_total(correct, platinum, album, booked):
    corrected = correct(booked, package_id=platinum.id, total_price=340)

    assert corrected.commission_amount_at_booking == 150 + 15


@pytest.mark.parametrize("field", ["package_id", "member_id"])
def test_a_package_or_member_of_another_business_is_refused(correct, world, booked, read, field):
    other = World.__new__(World)
    other.db = world.db
    other.business = world.save(type(world.business)(name="Other", owner_id=world.owner.user_id))
    other.category = world.save(type(world.category)(business_id=other.business.id, name="Other"))
    foreign = other.package("Theirs", price=1) if field == "package_id" else other.member("Frank Foreign")

    with pytest.raises(AppointmentError):
        correct(booked, **{field: foreign.id, "total_price": 500})
    assert read(booked).price_at_booking == 200


def test_completing_an_unresolved_booking_moves_it_to_pending(correct, world, platinum):
    unresolved = world.appointment(status="needs_assignment", member_id=None, booked_on=date(2026, 3, 1))

    corrected = correct(unresolved, package_id=platinum.id, member_id=world.photographer.id)

    assert corrected.status == "pending"
    assert _amounts(corrected) == (400, 80, 320, 200, 50)


def test_a_booking_still_missing_something_stays_needs_assignment(correct, world, platinum):
    unresolved = world.appointment(status="needs_assignment", member_id=None)

    corrected = correct(unresolved, package_id=platinum.id)

    assert corrected.status == "needs_assignment" and corrected.commission_amount_at_booking is None


def test_pricing_an_unpriced_package_calculates_the_commission(correct, world):
    package = world.package("Unpriced")
    world.commission(world.photographer, package, 60, since=BEFORE)
    unresolved = world.appointment(status="needs_assignment", package_id=package.id)

    corrected = correct(unresolved, total_price=150)

    assert _amounts(corrected)[:4] == (150, 0, 150, 60)
    assert corrected.status == "pending"


def test_corrections_work_on_hosted_timestamps(hosted_timestamps, correct, platinum, album, booked):
    assert correct(booked, package_id=platinum.id).price_at_booking == 440


def test_a_price_taking_effect_during_the_booked_on_day_applies(correct, world, booked):
    later = world.package("Later", price=300, since=datetime(2026, 1, 1))
    world.package_price(later, 360, since=datetime(2026, 3, 1, 18))

    assert correct(booked, package_id=later.id).price_at_booking == 360
