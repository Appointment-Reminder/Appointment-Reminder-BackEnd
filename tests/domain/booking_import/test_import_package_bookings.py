"""Importing Package bookings from the sheet."""
from datetime import date, datetime

import pytest

from app.domain.booking_import.errors import ImportSetupError
from tests.domain.booking_import.conftest import row


def test_a_dry_run_counts_but_saves_nothing(run, saved):
    report = run(row(), commit=False)

    assert (report.committed, report.created, report.rejected) == (False, 1, [])
    assert saved() == []


def test_a_committed_row_keeps_the_sheet_amounts(run, saved, world, package):
    report = run(row())

    [appointment] = saved()
    assert (report.committed, report.created) == (True, 1)
    assert (appointment.price_at_booking, appointment.deposit_amount, appointment.remaining_amount) == (180, 50, 130)
    assert appointment.commission_amount_at_booking == 130
    assert appointment.commission_percent_at_booking is None
    assert appointment.member_id == world.photographer.id
    assert appointment.package_id == package.id and appointment.package_price_id is not None
    assert appointment.created_at == datetime(2026, 3, 1, 9)
    assert (appointment.appointment_duration, appointment.referral_source, appointment.form_id) == (
        30, "Instagram", None)
    assert (appointment.client_first_name, appointment.client_last_name, appointment.client_email,
            appointment.client_phone) == ("Ada", "Byron", "ada@x.com", "+33 600")


def test_the_owner_earns_no_commission_and_their_shares_are_not_checked(run, saved, world):
    run(row(photographer="Olivia Owner", photographer_share=999.0, owner_share=0.0))

    [appointment] = saved()
    assert appointment.member_id == world.owner.id
    assert appointment.commission_amount_at_booking == 0


def test_past_shoots_are_completed_and_future_ones_pending(run, saved):
    run(row(), row(sheet_id=2, appointment_date=datetime(2026, 11, 1, 10), client_email="b@x.com",
                   client_first_name="Bea"))

    assert [a.status for a in saved()] == ["completed", "pending"]


def test_the_price_version_in_effect_at_submission_is_linked_else_the_earliest(run, saved, world, package):
    later = world.package_price(package, 220, since=datetime(2026, 5, 1))

    run(row(sheet_id=1, submission_date=datetime(2025, 6, 1)),
        row(sheet_id=2, submission_date=datetime(2026, 6, 1), appointment_date=datetime(2026, 7, 1)))

    first, second = saved()
    assert first.package_price_id != later.id and second.package_price_id == later.id
    assert second.price_at_booking == 180   # the amounts always come from the sheet


def test_packages_and_photographers_match_despite_spacing_in_the_sheet(run, saved):
    report = run(row(package="A - 30\u00a0MINUTES ", photographer="  paula  photo "))

    assert report.rejected == [] and len(saved()) == 1


@pytest.mark.parametrize("values, reason", [
    (dict(package="Z - 9 HOURS"), "unknown Package"),
    (dict(photographer="Nobody Known"), "unknown photographer"),
    (dict(appointment_date="soon"), "invalid appointment date"),
    (dict(submission_date=datetime(1900, 1, 9)), "invalid submission date"),
    (dict(price=None), "invalid price"),
    (dict(deposit=-1.0), "invalid deposit"),
    (dict(owner_share=10.0), "shares do not add up"),
])
def test_a_row_that_cannot_be_placed_is_rejected_without_stopping_the_others(run, saved, values, reason):
    report = run(row(sheet_id=7, **values), row(sheet_id=8, client_email="b@x.com", client_first_name="Bea"))

    assert report.created == 1 and len(saved()) == 1
    [rejection] = report.rejected
    assert rejection.sheet_id == 7 and reason in rejection.reason


def test_a_package_with_no_price_version_rejects_the_row(run, saved, world):
    world.package("Unpriced")

    report = run(row(package="Unpriced"))

    assert "no price" in report.rejected[0].reason and saved() == []


@pytest.mark.parametrize("cell", [None, "", "None|0|0|1|false", "To Decide Later|0|0|1|false;;None|0|0|1|false"])
def test_placeholder_addon_entries_are_ignored(run, saved, cell):
    report = run(row(addons=cell))

    [appointment] = saved()
    assert report.rejected == [] and appointment.addons == [] and appointment.price_at_booking == 180


def test_a_photographer_mapping_to_another_business_stops_the_run(db_session, world, run, saved):
    from app.Dependency.booking_import import booking_import_service

    with pytest.raises(ImportSetupError):
        booking_import_service(db_session).import_rows(world.business.id, {"Paula Photo": 999999}, [row()], commit=True)
    assert saved() == []


def test_the_booked_on_date_is_the_sheets_submission_date(run, saved):
    run(row(submission_date=datetime(2026, 3, 1, 23, 30)))

    [appointment] = saved()
    assert appointment.booked_on == date(2026, 3, 1)
