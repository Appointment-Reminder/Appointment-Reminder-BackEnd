# tests/domain/overview/test_period_income.py
"""Income derived from frozen amounts, status and dates (ADR 0002), and who may ask."""
import pytest
from datetime import date, datetime, timezone

from app.domain.appointment.models.appointment_state_machine import AppointmentStatus as S
from app.domain.business.errors.business_errors import BusinessError, UnauthorizedBusinessAction
from app.domain.business.models.business_member_model import MemberRole
from app.domain.overview.errors.overview_errors import InvalidPeriod
from tests.domain.overview.conftest import appointment, line


def figures(overview, **kw):
    return overview(**kw).business


class TestIncomeFigures:
    def test_worked_example_deposit_on_booking_and_balance_on_the_shoot(self, read, overview):
        read.appointments = [appointment()]

        b = figures(overview)

        assert (b.deposit_income, b.shooting_income, b.total_income) == (50, 200, 250)
        assert (b.photographer_share_total, b.owner_share_total) == (70, 180)

    def test_deposit_and_shooting_income_are_dated_separately(self, read, overview):
        read.appointments = [appointment(booked=datetime(2026, 9, 20), on=datetime(2026, 10, 10))]

        b = figures(overview)
        assert (b.deposit_income, b.shooting_income) == (0, 200)

        read.appointments = [appointment(booked=datetime(2026, 10, 2), on=datetime(2026, 11, 20, 10))]
        b = figures(overview)
        assert (b.deposit_income, b.shooting_income, b.outstanding_balance) == (50, 0, 0)

    def test_a_canceled_appointment_keeps_only_its_retained_deposit(self, read, overview):
        read.appointments = [appointment(status=S.CANCELED)]

        b = figures(overview)

        assert (b.deposit_income, b.shooting_income, b.outstanding_balance) == (50, 0, 0)
        assert (b.booked_revenue, b.appointments_made, b.photographer_share_total) == (0, 0, 0)

    def test_a_refunded_appointment_counts_for_nothing(self, read, overview):
        read.appointments = [appointment(status=S.REFUNDED)]

        b = figures(overview)

        assert (b.total_income, b.booked_revenue, b.appointments_made, b.outstanding_balance) == (0, 0, 0, 0)

    def test_a_future_appointment_is_outstanding_balance_and_owes_no_commission_yet(self, read, overview):
        read.appointments = [appointment(on=datetime(2026, 10, 25, 10))]

        b = figures(overview)

        assert (b.deposit_income, b.shooting_income, b.outstanding_balance) == (50, 0, 200)
        assert b.photographer_share_total == 0

    def test_appointments_made_count_the_shoots_done_and_booked_the_bookings(self, read, overview):
        read.appointments = [appointment(on=datetime(2026, 12, 1)), appointment(booked=datetime(2026, 9, 1))]

        b = figures(overview)

        assert (b.appointments_booked, b.booked_revenue) == (1, 250)
        assert (b.appointments_made, b.shot_revenue) == (1, 250)

    def test_a_shoot_still_to_come_is_not_made_and_a_canceled_booking_is_not_booked(self, read, overview):
        read.appointments = [appointment(on=datetime(2026, 10, 25)), appointment(status=S.CANCELED)]

        b = figures(overview)

        assert (b.appointments_made, b.appointments_booked, b.shot_revenue) == (0, 1, 0)

    def test_the_average_appointment_value_is_the_full_price_of_the_shoots_done(self, read, overview):
        read.appointments = [appointment(price=200.0), appointment(price=400.0, addons=[line(1, 30.0)]),
                             appointment(price=1000.0, on=datetime(2026, 12, 1))]

        b = figures(overview)

        assert (b.shot_revenue, b.appointments_made, b.average_appointment_value) == (600, 2, 300)

    def test_an_empty_period_returns_zeros(self, overview):
        b = figures(overview)

        assert (b.total_income, b.deposit_income, b.shooting_income, b.outstanding_balance, b.booked_revenue,
                b.appointments_made, b.photographer_share_total, b.owner_share_total) == (0, 0, 0, 0, 0, 0, 0, 0)

    def test_money_is_rounded_to_cents(self, read, overview):
        read.appointments = [appointment(price=100.0, deposit=33.333, commission=0)]
        read.appointments[0].remaining_amount = 66.667

        b = figures(overview)

        assert (b.deposit_income, b.shooting_income, b.total_income) == (33.33, 66.67, 100.0)


class TestPeriodDays:
    def test_the_to_day_is_included_in_full(self, read, overview):
        read.appointments = [appointment(booked=datetime(2026, 10, 31, 23, 59))]

        assert figures(overview).deposit_income == 50

    def test_a_booking_just_after_midnight_paris_lands_on_the_paris_day(self, read, overview):
        # 2026-10-31 23:30 UTC is 2026-11-01 00:30 in Paris (CET after the DST change on the 25th).
        read.appointments = [appointment(booked=datetime(2026, 10, 31, 23, 30, tzinfo=timezone.utc))]

        assert figures(overview).deposit_income == 0
        assert figures(overview, period=(date(2026, 11, 1), date(2026, 11, 30))).deposit_income == 50

    def test_the_first_day_starts_at_midnight_paris(self, read, overview):
        # 2026-09-30 22:30 UTC is 2026-10-01 00:30 in Paris (CEST).
        read.appointments = [appointment(booked=datetime(2026, 9, 30, 22, 30, tzinfo=timezone.utc))]

        assert figures(overview).deposit_income == 50

    def test_from_after_to_is_rejected(self, overview):
        with pytest.raises(InvalidPeriod):
            overview(period=(date(2026, 10, 5), date(2026, 10, 1)))

    def test_an_unknown_grouping_is_rejected(self, overview):
        with pytest.raises(InvalidPeriod):
            overview(group_by="year")


class TestAddonIncome:
    def test_income_is_split_into_deposit_shooting_and_addons(self, read, overview):
        read.appointments = [appointment(price=330.0, addons=[line(1, 30.0), line(2, 100.0, quantity=2)])]

        b = figures(overview)

        assert (b.deposit_income, b.shooting_income, b.addons_income) == (50, 150, 130)
        assert b.deposit_income + b.shooting_income + b.addons_income == b.total_income == 330

    @pytest.mark.parametrize("kw", [dict(status=S.CANCELED), dict(status=S.REFUNDED),
                                    dict(on=datetime(2026, 10, 25))])
    def test_addons_of_canceled_refunded_or_future_appointments_are_not_income(self, read, overview, kw):
        read.appointments = [appointment(price=280.0, addons=[line(1, 30.0)], **kw)]

        assert figures(overview).addons_income == 0


class TestPhotographerShare:
    @pytest.mark.parametrize("kw", [dict(status=S.CANCELED), dict(status=S.REFUNDED),
                                    dict(on=datetime(2026, 10, 25)), dict(member_id=1), dict(member_id=None)])
    def test_owes_nothing_when_canceled_refunded_future_owner_or_unassigned(self, read, overview, kw):
        read.appointments = [appointment(**kw)]

        assert figures(overview).photographer_share_total == 0

    def test_owner_share_total_keeps_every_deposit_and_the_owners_own_appointments(self, read, overview):
        read.appointments = [appointment(), appointment(member_id=1, commission=40.0),
                             appointment(status=S.CANCELED)]

        b = figures(overview)

        assert (b.total_income, b.photographer_share_total, b.owner_share_total) == (250 + 250 + 50, 70, 480)

    def test_a_commission_larger_than_the_balance_is_reported_as_frozen_and_flagged(self, read, overview):
        read.appointments = [appointment(commission=300.0), appointment()]

        b = figures(overview)

        assert (b.photographer_share_total, b.commissions_above_balance) == (370, 1)
        assert b.owner_share_total == 500 - 370

    def test_the_commission_is_read_with_the_current_role_of_the_member(self, read, members, overview):
        read.appointments = [appointment(member_id=7)]
        members[2].role = MemberRole.OWNER  # Paula is now an owner

        assert figures(overview).photographer_share_total == 0


class TestShares:
    def test_each_category_splits_into_an_owner_share_and_a_photographer_share(self, read, overview):
        read.appointments = [appointment(price=330.0, commission=70.0, addons=[line(1, 30.0, commission=10.0),
                                                                              line(2, 100.0, quantity=2)])]

        b = figures(overview)

        assert (b.photographer_share_deposit, b.photographer_share_shooting, b.photographer_share_addons) == (0, 60, 10)
        assert (b.owner_share_deposit, b.owner_share_shooting, b.owner_share_addons) == (50, 90, 120)
        assert (b.photographer_share_total, b.owner_share_total) == (70, 260)

    def test_the_owners_own_appointment_has_no_photographer_share(self, read, overview):
        read.appointments = [appointment(member_id=1, commission=40.0)]

        b = figures(overview)

        assert (b.photographer_share_total, b.owner_share_shooting, b.owner_share_total) == (0, 200, 250)

    def test_the_photographer_share_rate_is_the_share_of_the_value_of_the_shoots_done(self, read, overview):
        read.appointments = [appointment(), appointment(on=datetime(2026, 12, 1))]

        assert figures(overview).photographer_share_rate == pytest.approx(70 / 250)

    def test_the_rate_is_empty_when_nothing_was_shot(self, overview):
        assert figures(overview).photographer_share_rate is None


class TestAccess:
    def test_the_owner_sees_owner_share_total(self, read, overview):
        read.appointments = [appointment()]

        assert overview().business.owner_share_total == 180

    def test_an_admin_sees_the_business_without_owner_share_total(self, read, overview, as_member):
        as_member(2)
        read.appointments = [appointment()]

        result = overview()

        assert result.business.total_income == 250
        assert result.business.owner_share_total is None

    def test_the_caller_is_told_which_member_they_are(self, overview, as_member):
        for member_id in (1, 2, 7):
            as_member(member_id)
            assert overview().my_member_id == member_id

    def test_a_non_member_is_refused(self, overview):
        with pytest.raises(BusinessError):
            overview(business_id=999)

    def test_an_assistant_is_refused(self, members, overview):
        members[0].role = MemberRole.ASSISTANT

        with pytest.raises(UnauthorizedBusinessAction):
            overview()


def test_appointments_without_a_price_count_as_zero(overview, read):
    read.appointments = [appointment(price=None, deposit=None, commission=None, member_id=None, package_id=None,
                                     remaining_amount=None, status=S.NEEDS_ASSIGNMENT)]

    result = overview(group_by="month")

    figures = result.business
    assert (figures.total_income, figures.booked_revenue, figures.shot_revenue) == (0, 0, 0)
    assert figures.outstanding_balance == 0 and figures.photographer_share_total == 0
    assert (figures.appointments_booked, figures.appointments_made) == (1, 1)
    assert [point.income for point in result.series] == [0]

