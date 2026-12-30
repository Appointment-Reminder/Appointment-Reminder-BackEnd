"""Add-ons on the sheet rows: `name|unit price|unit photographer share|quantity|flag`, separated by `;;`."""
from datetime import datetime

import pytest

from tests.domain.booking_import.conftest import row

CELL = "Additional Person|20|10|3|false;;Express Editing|70|35|1|false"


@pytest.fixture
def catalogue(world):
    person = world.addon("Additional Person", price=25, has_quantity=True, has_duration=True, duration_minutes=10)
    express = world.addon("Express Editing\u00a0", price=75)
    return person, express


def test_each_addon_is_booked_with_the_sheet_amounts_and_folded_into_the_totals(run, saved, catalogue):
    person, express = catalogue

    report = run(row(addons=CELL))

    assert report.rejected == []
    [appointment] = saved()
    assert [(l.addon_id, l.quantity, l.unit_price, l.price_total, l.unit_commission_amount, l.commission_total,
             l.unit_commission_percent) for l in appointment.addons] == [
        (person.id, 3, 20, 60, 10, 30, None), (express.id, 1, 70, 70, 35, 35, None)]
    assert (appointment.price_at_booking, appointment.deposit_amount, appointment.remaining_amount) == (310, 50, 260)
    assert appointment.commission_amount_at_booking == 130 + 30 + 35
    assert appointment.appointment_duration == 30 + 3 * 10


def test_the_owner_earns_nothing_on_addons(run, saved, catalogue):
    run(row(addons=CELL, photographer="Olivia Owner"))

    [appointment] = saved()
    assert appointment.commission_amount_at_booking == 0
    assert [l.commission_total for l in appointment.addons] == [0, 0]
    assert appointment.price_at_booking == 310


def test_the_addon_price_version_at_submission_is_linked_else_the_earliest(run, saved, world, catalogue):
    person, _ = catalogue
    later = world.addon_price(person, 30, since=datetime(2026, 5, 1))
    entry = "Additional Person|20|10|1|false"

    run(row(sheet_id=1, addons=entry, submission_date=datetime(2025, 6, 1)),
        row(sheet_id=2, addons=entry, submission_date=datetime(2026, 6, 1), appointment_date=datetime(2026, 7, 1)))

    first, second = saved()
    assert first.addons[0].addon_price_id != later.id and second.addons[0].addon_price_id == later.id
    assert second.addons[0].unit_price == 20


def test_the_same_addon_listed_twice_at_the_same_amounts_is_one_line(run, saved, catalogue):
    run(row(addons="Additional Person|20|10|1|false;;Additional Person|20|10|2|false"))

    [appointment] = saved()
    assert [(l.quantity, l.price_total, l.commission_total) for l in appointment.addons] == [(3, 60, 30)]


@pytest.mark.parametrize("cell, reason", [
    ("Drone|20|10|1|false", "unknown Add-on"),
    ("Unpriced|20|10|1|false", "no price"),
    ("Additional Person|20|10|0|false", "invalid Add-on quantity"),
    ("Additional Person|20|10|1.5|false", "invalid Add-on quantity"),
    ("Additional Person|free|10|1|false", "invalid Add-on price"),
    ("Additional Person|20", "unreadable Add-on"),
    ("Additional Person|20|10|1|false;;Additional Person|30|10|1|false", "listed twice"),
])
def test_an_addon_that_cannot_be_placed_rejects_the_whole_row(run, saved, world, catalogue, cell, reason):
    world.addon("Unpriced")

    report = run(row(addons=cell))

    assert reason in report.rejected[0].reason and report.created == 0
    assert saved() == []
