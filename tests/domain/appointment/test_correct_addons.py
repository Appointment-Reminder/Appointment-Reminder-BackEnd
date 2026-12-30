"""Appointment Correction of the Add-on lines: the given list is what the appointment carries afterwards."""
from datetime import date, datetime

import pytest

from app.domain.appointment.errors.appointment_error import AppointmentError
from app.domain.appointment.models.appointment_correction import AddonLineCorrection as Line

BEFORE, AFTER = datetime(2026, 1, 1), datetime(2026, 5, 1)  # `booked` was made on 2026-03-01 for a session on 2026-06-01


@pytest.fixture
def album(world, booked, add_line):
    """On the booking already: 2 x 40, 15 each for the photographer. The catalogue now says otherwise."""
    addon = world.addon("Album", price=99, has_quantity=True)
    add_line(booked, addon, world.addon_price(addon, 99, since=AFTER), quantity=2, commission=15)
    return addon


@pytest.fixture
def drone(world):
    addon = world.addon("Drone", price=50, since=BEFORE, has_duration=True, duration_minutes=20)
    world.addon_price(addon, 70, since=AFTER)
    world.addon_commission(world.photographer, addon, 10, percent=True, since=BEFORE)
    return addon


def _lines(a):
    return [(l.addon_id, l.quantity, l.unit_price, l.price_total, l.commission_total) for l in a.addons]


def _amounts(a):
    return a.price_at_booking, a.deposit_amount, a.remaining_amount, a.commission_amount_at_booking


@pytest.mark.parametrize("status", ["completed", "canceled", "refunded"])
def test_lines_are_added_at_the_session_day_rates_on_closed_appointments(correct, world, booked, album, drone, status):
    booked.status = status
    world.save(booked)

    corrected = correct(booked, addons=[Line(album.id), Line(drone.id)])

    assert _lines(corrected) == [(album.id, 2, 40, 80, 30), (drone.id, 1, 70, 70, 7)]
    assert _amounts(corrected) == (350, 50, 300, 117)
    assert corrected.appointment_duration == 80
    assert corrected.status == status


def test_a_line_left_out_is_removed_and_the_package_part_stays(correct, booked, album):
    corrected = correct(booked, addons=[])

    assert corrected.addons == []
    assert _amounts(corrected) == (200, 50, 150, 80)
    assert corrected.commission_percent_at_booking == 40


def test_a_quantity_change_keeps_the_frozen_unit_values(correct, booked, album):
    corrected = correct(booked, addons=[Line(album.id, quantity=3)])

    assert _lines(corrected) == [(album.id, 3, 40, 120, 45)]
    assert _amounts(corrected) == (320, 50, 270, 125)


def test_a_lines_unit_price_and_commission_can_be_typed(correct, booked, album):
    corrected = correct(booked, addons=[Line(album.id, unit_price=25, unit_commission_amount=4)])

    assert _lines(corrected) == [(album.id, 2, 25, 50, 8)]
    assert _amounts(corrected) == (250, 50, 200, 88)


def test_adding_an_addon_priced_only_after_the_session_takes_the_earliest(correct, world, booked):
    later = world.addon("Later", price=33, since=datetime(2026, 7, 1))

    corrected = correct(booked, addons=[Line(later.id)])

    assert _lines(corrected) == [(later.id, 1, 33, 33, 0)]


def test_a_new_member_also_recalculates_the_new_lines(correct, world, booked, album, drone):
    second = world.member("Pierre Second")
    world.addon_commission(second, drone, 30, percent=True, since=BEFORE)

    corrected = correct(booked, member_id=second.id, addons=[Line(album.id), Line(drone.id)])

    assert [l.commission_total for l in corrected.addons] == [0, 21]
    assert corrected.commission_amount_at_booking == 21


def test_typed_totals_override_the_lines(correct, booked, album):
    corrected = correct(booked, addons=[], total_price=500, commission_amount=1)

    assert _amounts(corrected) == (500, 50, 450, 1)


def test_an_unresolved_booking_can_be_priced_and_given_addons_at_once(correct, world, gold, drone):
    unresolved = world.appointment(status="needs_assignment", booked_on=date(2026, 3, 1))

    corrected = correct(unresolved, package_id=gold.id, addons=[Line(drone.id)])

    assert _amounts(corrected) == (270, 50, 220, 87)
    assert corrected.status == "pending"


@pytest.mark.parametrize("bad", [
    Line(999999),
    Line(0, quantity=0),
    Line(0, unit_price=-1),
    Line(0, unit_commission_amount=-1),
])
def test_one_invalid_line_rejects_the_whole_correction(correct, world, booked, album, drone, read, bad):
    if bad.addon_id == 0:
        bad = Line(album.id, quantity=bad.quantity, unit_price=bad.unit_price,
                   unit_commission_amount=bad.unit_commission_amount)
    lines = [bad] if bad.addon_id == album.id else [Line(album.id, quantity=5), bad]

    with pytest.raises(AppointmentError):
        correct(booked, addons=[Line(drone.id), *lines], commission_amount=3)

    after = read(booked)
    assert _lines(after) == [(album.id, 2, 40, 80, 30)] and _amounts(after) == (280, 50, 230, 110)


@pytest.mark.parametrize("rule", ["listed twice", "no quantity", "other category", "no price"])
def test_lines_that_break_the_catalogue_rules_are_refused(correct, world, booked, read, rule):
    if rule == "listed twice":
        addon = world.addon("X", price=1)
        desired = [Line(addon.id), Line(addon.id)]
    elif rule == "no quantity":
        desired = [Line(world.addon("X", price=1).id, quantity=2)]
    elif rule == "other category":
        other = world.save(type(world.category)(business_id=world.business.id, name="Weddings"))
        desired = [Line(world.addon("X", price=1, category_id=other.id).id)]
    else:
        desired = [Line(world.addon("X").id)]

    with pytest.raises(AppointmentError):
        correct(booked, addons=desired)
    assert read(booked).addons == []


def test_existing_lines_stay_when_the_new_package_is_in_another_category(correct, world, booked, add_line):
    addon = world.addon("Only sessions", price=10, category_id=world.category.id)
    add_line(booked, addon, world.addon_price(addon, 10, since=AFTER))
    weddings = world.save(type(world.category)(business_id=world.business.id, name="Weddings"))
    wedding = world.package("Wedding", price=900, category=weddings)

    corrected = correct(booked, package_id=wedding.id, addons=[Line(addon.id)])

    assert [l.addon_id for l in corrected.addons] == [addon.id]


def test_nothing_is_saved_when_the_write_fails(correct, db_session, booked, album, drone, read, monkeypatch):
    def fail():
        raise RuntimeError("database gone")

    monkeypatch.setattr(db_session, "commit", fail)
    with pytest.raises(RuntimeError):
        correct(booked, addons=[Line(drone.id)])
    monkeypatch.undo()

    assert _lines(read(booked)) == [(album.id, 2, 40, 80, 30)]


def test_removing_lines_never_leaves_a_negative_commission(correct, booked, album):
    correct(booked, commission_amount=0)

    corrected = correct(booked, addons=[])

    assert corrected.commission_amount_at_booking == 0


@pytest.mark.parametrize("lower", ["removed", "repriced"])
def test_lines_cannot_bring_the_total_below_the_deposit(correct, booked, album, read, lower):
    correct(booked, deposit_amount=250)
    desired = [] if lower == "removed" else [Line(album.id, unit_price=1)]

    with pytest.raises(AppointmentError):
        correct(booked, addons=desired)

    assert _amounts(read(booked)) == (280, 250, 30, 110)
