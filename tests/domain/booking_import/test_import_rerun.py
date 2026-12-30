"""Running the import again, or after Jotform bookings arrived, creates no duplicates."""
from datetime import datetime

import pytest

from tests.domain.booking_import.conftest import row


@pytest.fixture
def jotform_booking(world, package):
    def booking(**values):
        defaults = dict(client_first_name="Ada", client_last_name="Byron", client_email="ada@x.com",
                        client_phone="+1 555", appointment_date=datetime(2026, 4, 1, 10), status="pending",
                        price_at_booking=999, deposit_amount=99, remaining_amount=900)
        defaults.update(values)
        return world.booking(package, **defaults)
    return booking


@pytest.mark.parametrize("values", [
    dict(client_email="ADA@X.COM ", client_first_name="Augusta"),
    dict(client_email="other@x.com", client_first_name=" a\u0301da ", client_last_name="BYRON"),
])
def test_a_row_matches_on_email_or_name_within_three_days(run, saved, jotform_booking, values):
    jotform_booking(appointment_date=datetime(2026, 4, 4, 18))

    report = run(row(**values))

    assert (report.created, report.skipped, report.rejected) == (0, 1, [])
    assert len(saved()) == 1


def test_a_shoot_more_than_three_days_apart_is_another_booking(run, saved, jotform_booking):
    jotform_booking(appointment_date=datetime(2026, 4, 5, 10))

    assert run(row()).created == 1
    assert len(saved()) == 2


def test_a_match_only_fills_in_missing_contact_details(run, saved, jotform_booking):
    jotform_booking(client_phone="", client_last_name="", client_email="ada@x.com")

    report = run(row(client_phone="+33 700", price=180.0, deposit=50.0))

    [appointment] = saved()
    assert (report.filled, report.skipped, report.created) == (1, 0, 0)
    assert (appointment.client_phone, appointment.client_last_name) == ("+33 700", "Byron")
    assert (appointment.price_at_booking, appointment.deposit_amount, appointment.remaining_amount) == (999, 99, 900)
    assert appointment.status == "pending" and appointment.addons == []


def test_a_dry_run_counts_a_fill_without_saving_it(run, saved, jotform_booking):
    jotform_booking(client_phone=None)

    report = run(row(), commit=False)

    assert report.filled == 1 and saved()[0].client_phone is None


def test_a_matched_row_does_not_need_a_known_package(run, jotform_booking):
    jotform_booking()

    report = run(row(package="Z - 9 HOURS"))

    assert (report.skipped, report.rejected) == (1, [])


def test_one_appointment_takes_only_the_closest_row(run, saved, jotform_booking):
    jotform_booking(appointment_date=datetime(2026, 4, 3, 10))

    report = run(row(sheet_id=1, appointment_date=datetime(2026, 4, 1, 10)),
                 row(sheet_id=2, appointment_date=datetime(2026, 4, 3, 11)))

    assert (report.created, report.skipped) == (1, 1)
    assert [a.appointment_date.day for a in saved()] == [1, 3]


def test_a_returning_client_keeps_both_bookings(run, saved, jotform_booking):
    jotform_booking(appointment_date=datetime(2026, 4, 1, 10))
    jotform_booking(appointment_date=datetime(2026, 4, 2, 10))

    report = run(row(sheet_id=1, appointment_date=datetime(2026, 4, 2, 10)),
                 row(sheet_id=2, appointment_date=datetime(2026, 4, 1, 10)))

    assert (report.created, report.skipped) == (0, 2)


@pytest.mark.parametrize("timestamps", ["naive", "hosted"])
def test_a_second_committed_run_creates_nothing(request, run, saved, world, timestamps):
    if timestamps == "hosted":
        request.getfixturevalue("hosted_timestamps")
    world.addon("Album", price=40)
    rows = [row(sheet_id=1, addons="Album|40|20|1|false"),
            row(sheet_id=2, appointment_date=datetime(2026, 4, 2, 10)),
            row(sheet_id=3, client_email="", client_first_name="Bea", appointment_date=datetime(2027, 1, 5, 0, 30))]
    assert run(*rows).created == 3

    report = run(*rows)

    assert (report.created, report.filled, report.skipped, report.rejected) == (0, 0, 3, [])
    assert len(saved()) == 3
