"""The Package Commission on manual bookings, reassignment and unassignment."""
from datetime import datetime
from unittest.mock import Mock

import pytest

from app.api.models.appointment_model import AppointmentCreate
from app.domain.addon.models.effective import end_of_day
from app.domain.addon.models.appointment_addon import AppointmentAddon
from app.domain.addon.service.appointment_addon_service import AppointmentAddonService
from app.domain.appointment.models.appointment_model import Appointment
from app.domain.appointment.models.appointment_state_machine import AppointmentEvent, AppointmentStatus
from app.domain.appointment.service.appointment_service import AppointmentService
from app.domain.business.models.business_member_model import MemberRole
from app.domain.business.models.member_commission import MemberCommission
from app.domain.core.paris_time import paris_today

BOOKED = datetime(2026, 9, 15, 10, 0)
ENTERED = datetime(2026, 11, 1)  # when the row was typed in; no rate is read from it


def _version(amount, pct):
    return MemberCommission(id=1, business_member_id=8, package_id=1, commission_amount=amount,
                            commission_isPercentage=pct, effective_from=datetime(2026, 9, 1))


@pytest.fixture
def member_repo():
    repo = Mock()
    repo.get_member_by_id.side_effect = lambda member_id: Mock(id=member_id, business_id=100)
    repo.get_commission_at_date.return_value = _version(20, True)
    repo.get_member.return_value = Mock(id=1, role=MemberRole.OWNER)
    return repo


@pytest.fixture
def lines():
    repo = Mock()
    repo.stored = []
    repo.list_for_appointment.side_effect = lambda appointment_id: list(repo.stored)
    repo.list_for_appointments.return_value = {}
    repo.list_unresolved_addons_for_appointments.return_value = {}
    return repo


def _appointment(**overrides):
    values = dict(
        id=1, business_id=100, member_id=7, form_id=None, package_id=1, package_price_id=1,
        client_first_name="a", client_last_name="b", client_phone=None, client_email=None, referral_source=None,
        price_at_booking=500.0, deposit_amount=100.0, remaining_amount=400.0,
        commission_percent_at_booking=10.0, commission_amount_at_booking=50.0,
        appointment_date=datetime(2026, 12, 1), appointment_location=None, appointment_duration=60,
        appointment_note=None, number_of_persons=None, privacy_opt_out=None,
        status=AppointmentStatus.PENDING, booked_on=BOOKED.date(), created_at=ENTERED, updated_at=ENTERED,
    )
    values.update(overrides)
    return Appointment(**values)


@pytest.fixture
def appointment_repo():
    repo = Mock()
    repo.create.side_effect = lambda a: a
    repo.update.side_effect = lambda appointment, appointment_id: _appointment()
    return repo


@pytest.fixture
def service(appointment_repo, member_repo, lines):
    guard = Mock()
    guard.ensure_is_a_member.return_value = Mock(id=1, role=MemberRole.OWNER)
    commission_repo = Mock()
    commission_repo.get_history.return_value = []
    addon_service = AppointmentAddonService(
        appointment_repo=appointment_repo, appointment_addon_repo=lines, addon_repo=Mock(), package_repo=Mock(),
        price_repo=Mock(), commission_repo=commission_repo, business_guard=guard, addon_guard=Mock(),
    )
    return AppointmentService(
        appointment_repo=appointment_repo, business_member_repo=member_repo, business_guard=guard,
        appointment_addon_repo=lines, appointment_addon_service=addon_service, appointment_corrector=Mock(),
        package_price_repo=Mock(**{"get_package_price.return_value.package_id": 1}),
    )


def _book(service, **overrides):
    values = dict(
        member_id=8, business_id=100, package_id=1, package_price_id=1, client_first_name="a", client_last_name="b",
        client_phone=None, client_email=None, appointment_date=datetime(2026, 12, 1), price_at_booking=500.0,
        deposit_amount=100.0, remaining_amount=400.0, commission_percent_at_booking=99.0,
        commission_amount_at_booking=999.0,
    )
    values.update(overrides)
    created = service.create_appointment_by_business_member(AppointmentCreate(**values), Mock(id=9))
    return created.commission_percent_at_booking, created.commission_amount_at_booking


class TestManualBooking:
    def test_a_percentage_applies_to_the_price_and_client_values_are_ignored(self, service, member_repo):
        assert _book(service) == (20.0, 100.0)
        member_id, package_id, at = member_repo.get_commission_at_date.call_args.args
        assert (member_id, package_id) == (8, 1)
        assert at == end_of_day(paris_today())

    def test_a_flat_amount_is_taken_as_is(self, service, member_repo):
        member_repo.get_commission_at_date.return_value = _version(75, False)
        assert _book(service) == (None, 75.0)

    def test_no_version_in_effect_gives_zero(self, service, member_repo):
        member_repo.get_commission_at_date.return_value = None
        assert _book(service) == (None, 0.0)

    @pytest.mark.parametrize("missing", ["member_id", "package_id", "price_at_booking"])
    def test_no_member_package_or_price_gives_no_commission(self, service, missing):
        # without a Package there is no price of it to send either
        without = {missing: None, **({"package_price_id": None} if missing == "package_id" else {})}
        assert _book(service, **without) == (None, None)


def _line(price_total=100.0, commission_total=15.0):
    return AppointmentAddon(id=3, appointment_id=1, addon_id=4, addon_price_id=1, unit_duration=0, quantity=1, unit_price=price_total,
                            price_total=price_total, unit_commission_percent=None,
                            unit_commission_amount=commission_total, commission_total=commission_total)


def _reassign(service, appointment_repo, appointment, member_id=8):
    appointment_repo.get_appointment_by_id.return_value = appointment
    service.update_single_appointment(100, 1, Mock(member_id=member_id, booked_on=None, appointment_date=None), Mock(id=9))
    return appointment.commission_percent_at_booking, appointment.commission_amount_at_booking


class TestReassignment:
    def test_the_new_members_commission_applies_as_of_the_booking_date(
            self, service, appointment_repo, member_repo):
        appointment = _appointment()

        assert _reassign(service, appointment_repo, appointment) == (20.0, 100.0)
        member_repo.get_commission_at_date.assert_called_once_with(8, 1, end_of_day(BOOKED.date()))
        appointment_repo.update_totals.assert_called_once_with(appointment)

    def test_the_total_adds_the_addon_commissions_and_the_percentage_skips_addons(
            self, service, appointment_repo, lines):
        lines.stored = [_line(price_total=100.0, commission_total=15.0)]
        appointment = _appointment(price_at_booking=600.0, commission_amount_at_booking=65.0)

        # the member has no Add-on commission: the line drops to 0, the Package earns 20% of 500
        assert _reassign(service, appointment_repo, appointment) == (20.0, 100.0)
        assert lines.update.call_args.args[0].commission_total == 0

    def test_no_price_means_no_package_commission(self, service, appointment_repo):
        appointment = _appointment(price_at_booking=None, commission_percent_at_booking=None,
                                   commission_amount_at_booking=None)

        assert _reassign(service, appointment_repo, appointment) == (None, None)

    def test_the_member_already_assigned_changes_nothing(self, service, appointment_repo):
        appointment = _appointment()

        assert _reassign(service, appointment_repo, appointment, member_id=7) == (10.0, 50.0)
        appointment_repo.update_totals.assert_not_called()

    def test_unassigning_clears_the_whole_commission(self, service, lines):
        lines.stored = [_line()]
        appointment = _appointment(price_at_booking=600.0, commission_amount_at_booking=65.0)

        service.appointment_addon_service.unassign_member(appointment)

        assert (appointment.commission_percent_at_booking, appointment.commission_amount_at_booking) == (None, None)
        assert lines.update.call_args.args[0].commission_total is None


class TestUnassignEvent:
    def test_a_pending_appointment_goes_back_to_needs_assignment_without_commission(
            self, service, appointment_repo, lines):
        lines.stored = [_line()]
        appointment_repo.get_appointment_by_id.return_value = _appointment(
            price_at_booking=600.0, commission_amount_at_booking=65.0)
        appointment_repo.update_status.side_effect = lambda a: a

        result = service.advance(100, 1, AppointmentEvent.UNASSIGN, Mock(id=9))

        assert (result.status, result.member_id) == (AppointmentStatus.NEEDS_ASSIGNMENT, None)
        assert (result.commission_percent_at_booking, result.commission_amount_at_booking) == (None, None)
