"""Rows whose photographer is not reliable, and sheet names that differ from the catalogue's Aliases."""
from datetime import datetime

import pytest

from app.Dependency.booking_import import booking_import_service
from app.domain.booking_import.errors import ImportSetupError
from tests.domain.booking_import.conftest import NOW, row


@pytest.fixture
def run_with(db_session, world, package):
    def import_rows(*rows, **options):
        return booking_import_service(db_session, clock=lambda: NOW).import_rows(
            world.business.id, {"Paula Photo": world.photographer.id}, list(rows), commit=True, **options)
    return import_rows


@pytest.mark.parametrize("shoot", [datetime(2026, 4, 1, 10), datetime(2026, 11, 1, 10)])
def test_an_unassigned_photographers_row_needs_assignment(run_with, saved, world, package, shoot):
    video = world.addon("Video", price=30)

    report = run_with(
        row(photographer="Gabby Sy", appointment_date=shoot, addons="Video|30|20|1|x",
            photographer_share=None, owner_share=None),
        unassigned=["gabby  sy"])

    assert (report.created, report.rejected) == (1, [])
    [appointment] = saved()
    assert (appointment.member_id, appointment.status) == (None, "needs_assignment")
    assert appointment.package_id == package.id
    assert (appointment.price_at_booking, appointment.deposit_amount, appointment.remaining_amount) == (210, 50, 160)
    assert appointment.commission_amount_at_booking is None
    assert [(l.addon_id, l.price_total, l.commission_total) for l in appointment.addons] == [(video.id, 30, None)]


def test_a_photographer_cannot_be_both_assigned_and_unassigned(run_with, saved):
    with pytest.raises(ImportSetupError):
        run_with(row(), unassigned=["Paula Photo"])

    assert saved() == []


def test_sheet_names_are_linked_to_the_listed_package_and_addon(run_with, saved, world):
    listed = world.package("Disneyland, the long catalogue name", price=270, deposit=50)
    video = world.addon("Short Video", price=50)

    report = run_with(row(package="DISNEYLAND - 1 HR ", addons="Short Video € 30|30|20|1|x"),
                      packages={"disneyland - 1 hr": listed.id}, addons={"Short Video € 30": video.id})

    assert report.rejected == []
    [appointment] = saved()
    assert appointment.package_id == listed.id
    assert [(l.addon_id, l.unit_price) for l in appointment.addons] == [(video.id, 30)]


@pytest.mark.parametrize("option", ["packages", "addons"])
def test_a_listed_id_outside_the_business_stops_the_run(run_with, saved, option):
    with pytest.raises(ImportSetupError):
        run_with(row(), **{option: {"Anything": 999999}})

    assert saved() == []


def test_one_row_can_be_linked_to_another_package_than_its_name(run_with, saved, world, package):
    branding = world.package("Branding 30", price=250, deposit=60)

    report = run_with(
        row(sheet_id=341), row(sheet_id=2, client_email="b@x.com", client_first_name="Bea"),
        row_packages={341: branding.id})

    assert report.rejected == []
    assert sorted((a.client_first_name, a.package_id) for a in saved()) == [("Ada", branding.id), ("Bea", package.id)]


@pytest.mark.parametrize("row_packages", [{1: 999999}, {999999: None}])
def test_a_row_link_to_an_unknown_package_or_row_stops_the_run(run_with, saved, package, row_packages):
    row_packages = {sheet_id: target or package.id for sheet_id, target in row_packages.items()}

    with pytest.raises(ImportSetupError):
        run_with(row(), row_packages=row_packages)

    assert saved() == []
