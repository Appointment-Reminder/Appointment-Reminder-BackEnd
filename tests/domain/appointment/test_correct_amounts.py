"""Appointment Correction of the total price, deposit and total Commission."""
import pytest

from app.domain.appointment.errors.appointment_error import AppointmentError
from app.domain.business.errors.business_errors import BusinessError


def _amounts(a):
    return (a.price_at_booking, a.deposit_amount, a.remaining_amount, a.commission_amount_at_booking,
            a.commission_percent_at_booking)


@pytest.mark.parametrize("status", ["completed", "canceled", "refunded", "pending"])
def test_amounts_are_corrected_at_any_status_without_changing_it(correct, world, booked, status):
    booked.status = status
    world.save(booked)

    corrected = correct(booked, total_price=260, deposit_amount=60, commission_amount=90)

    assert _amounts(corrected) == (260, 60, 200, 90, None)
    assert corrected.status == status


@pytest.mark.parametrize("fields, amounts", [
    (dict(total_price=260), (260, 50, 210, 80, 40)),
    (dict(deposit_amount=0), (200, 0, 200, 80, 40)),
    (dict(commission_amount=0), (200, 50, 150, 0, None)),
    (dict(), (200, 50, 150, 80, 40)),
])
def test_untouched_values_stay(correct, booked, fields, amounts):
    assert _amounts(correct(booked, **fields)) == amounts


def test_total_price_and_commission_include_the_addons(correct, world, booked, add_line):
    addon = world.addon("Album", price=40)
    price = world.addon_price(addon, 40)
    add_line(booked, addon, price, commission=15)

    corrected = correct(booked, total_price=300, commission_amount=100)

    assert _amounts(corrected)[:4] == (300, 50, 250, 100)
    assert [(l.price_total, l.commission_total) for l in corrected.addons] == [(40, 15)]


def test_an_admin_can_correct(correct, world, booked):
    admin = world.member("Adam Admin", role="admin")

    assert correct(booked, by=admin, total_price=250).price_at_booking == 250


def test_a_photographer_cannot_correct_even_their_own_appointment(correct, world, booked, read):
    with pytest.raises(BusinessError):
        correct(booked, by=world.photographer, commission_amount=500)
    assert read(booked).commission_amount_at_booking == 80


@pytest.mark.parametrize("fields", [
    dict(total_price=-1),
    dict(commission_amount=-5),
    dict(deposit_amount=float("nan")),
    dict(total_price=250, deposit_amount=300),
])
def test_invalid_input_rejects_the_whole_correction(correct, booked, read, fields):
    with pytest.raises(AppointmentError):
        correct(booked, **{"commission_amount": 10, **fields})
    assert _amounts(read(booked)) == (200, 50, 150, 80, 40)


def test_the_total_cannot_go_below_the_addons(correct, world, booked, add_line, read):
    addon = world.addon("Album", price=40)
    add_line(booked, addon, world.addon_price(addon, 40))

    with pytest.raises(AppointmentError):
        correct(booked, total_price=30, deposit_amount=10)
    assert read(booked).price_at_booking == 240


def test_an_appointment_of_another_business_is_refused(db_session, world, booked, as_user):
    from app.domain.appointment.models.appointment_correction import AppointmentCorrection
    from tests.services import appointment_service

    with pytest.raises(AppointmentError):
        appointment_service(db_session).correct(
            world.business.id, 999999, AppointmentCorrection(total_price=1), as_user(world.owner))
