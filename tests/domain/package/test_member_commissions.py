"""Member Commission versions on Packages."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.domain.business.errors.business_errors import BusinessError
from app.domain.business.guard.business_guard import BusinessGuard
from app.domain.business.models.business_member_model import MemberRole
from app.domain.business.models.member_commission import MemberCommission
from app.domain.core.errors.errors import CommissionDateTaken, CommissionNotFound
from app.domain.package.errors.package_errors import PackageError
from app.domain.package.guard.package_guard import PackageGuard
from app.domain.package.service.package_service import PackageService

START = datetime(2026, 9, 1)


def _commission(id=5, amount=10, pct=True, effective_from=START):
    return MemberCommission(id=id, business_member_id=7, package_id=1, commission_amount=amount,
                            commission_isPercentage=pct, effective_from=effective_from)


@pytest.fixture
def member_repo():
    repo = Mock()
    repo.get_member_by_id.return_value = Mock(id=7, business_id=100, user_id=70)
    repo.get_member.return_value = Mock(id=1, role=MemberRole.OWNER)
    repo.get_commission_by_id.side_effect = lambda commission_id: _commission() if commission_id == 5 else None
    repo.get_commission_history.return_value = [_commission()]
    repo.set_commission.side_effect = lambda c: c
    repo.update_commission.side_effect = lambda c: c
    return repo


@pytest.fixture
def package_repo():
    repo = Mock()
    repo.get_package_by_id.return_value = Mock(id=1, business_id=100)
    return repo


@pytest.fixture
def service(package_repo, member_repo):
    return PackageService(
        package_repo=package_repo, price_repo=Mock(), member_repo=member_repo,
        business_guard=BusinessGuard(business_repo=Mock(), business_member_repo=member_repo),
        packages_guard=PackageGuard(package_repo=package_repo, package_price_repo=Mock()),
    )


@pytest.fixture
def user():
    return Mock(id=9)


def _not_admin(member_repo):
    member_repo.get_member.return_value = Mock(id=1, role=MemberRole.PHOTOGRAPHER)


class TestDelete:
    def test_the_version_is_deleted(self, service, member_repo, user):
        service.delete_member_commission(5, user)

        member_repo.delete_commission.assert_called_once_with(5)

    def test_an_unknown_version_is_not_found(self, service, user):
        with pytest.raises(CommissionNotFound, match="99"):
            service.delete_member_commission(99, user)

    def test_only_owner_or_admin(self, service, member_repo, user):
        _not_admin(member_repo)

        with pytest.raises(BusinessError):
            service.delete_member_commission(5, user)
        member_repo.delete_commission.assert_not_called()


class TestCreate:
    def test_the_same_start_is_refused(self, service, member_repo, user):
        with pytest.raises(CommissionDateTaken):
            service.create_member_commission(_commission(id=None), user)
        member_repo.set_commission.assert_not_called()

    def test_another_start_is_accepted(self, service, user):
        later = START + timedelta(days=400)

        assert service.create_member_commission(_commission(id=None, effective_from=later), user).effective_from == later

    def test_an_aware_date_is_stored_as_paris_time(self, service, user):
        aware = datetime(2027, 1, 1, tzinfo=timezone.utc)

        created = service.create_member_commission(_commission(id=None, effective_from=aware), user)

        assert created.effective_from == datetime(2027, 1, 1, 1, 0)

    @pytest.mark.parametrize("amount,pct", [(-1, False), (-1, True), (101, True)])
    def test_out_of_range_amount_is_rejected(self, service, member_repo, user, amount, pct):
        with pytest.raises(PackageError):
            service.create_member_commission(_commission(id=None, amount=amount, pct=pct), user)
        member_repo.set_commission.assert_not_called()


class TestCorrect:
    def test_the_version_keeps_its_id_and_date(self, service, member_repo, user):
        corrected = service.update_member_commission(Mock(id=5, commission_amount=150, commission_isPercentage=False), user)

        assert corrected == _commission(amount=150, pct=False)
        member_repo.set_commission.assert_not_called()

    @pytest.mark.parametrize("amount,pct", [(-1, False), (101, True)])
    def test_out_of_range_amount_is_rejected(self, service, member_repo, user, amount, pct):
        with pytest.raises(PackageError):
            service.update_member_commission(Mock(id=5, commission_amount=amount, commission_isPercentage=pct), user)
        member_repo.update_commission.assert_not_called()

    def test_only_owner_or_admin(self, service, member_repo, user):
        _not_admin(member_repo)

        with pytest.raises(BusinessError):
            service.update_member_commission(Mock(id=5, commission_amount=1, commission_isPercentage=False), user)
        member_repo.update_commission.assert_not_called()


class TestCurrentCommission:
    def test_the_version_in_effect_now_is_returned(self, service, member_repo, user):
        member_repo.get_commission_at_date.return_value = _commission()

        assert service.get_member_commission(7, 1, user) == _commission()
        member_id, package_id, at = member_repo.get_commission_at_date.call_args.args
        assert (member_id, package_id) == (7, 1)
        assert abs(datetime.now() - at) < timedelta(minutes=1)
        member_repo.get_member_by_id.assert_called_once_with(member_id=7)

    def test_no_version_in_effect_is_not_found(self, service, member_repo, user):
        member_repo.get_commission_at_date.return_value = None

        with pytest.raises(CommissionNotFound):
            service.get_member_commission(7, 1, user)

    def test_a_member_of_another_business_is_refused(self, service, member_repo, user):
        member_repo.get_member_by_id.return_value = Mock(id=7, business_id=555, user_id=70)

        with pytest.raises(BusinessError):
            service.get_member_commission(7, 1, user)
