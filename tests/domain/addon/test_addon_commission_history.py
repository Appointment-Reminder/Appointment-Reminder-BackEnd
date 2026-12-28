"""Listing, deleting and de-duplicating the dated Commission versions of an Add-on."""
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from app.domain.addon.errors.addon_errors import AddonError
from app.domain.addon.models.addon import Addon
from app.domain.addon.models.addon_commission import AddonCommission
from app.domain.business.errors.business_errors import BusinessError
from app.domain.core.errors.errors import CommissionDateTaken, CommissionNotFound

NOW = datetime(2026, 10, 4, 12, 0)


def _commission(id=1, days=0, effective_from=None):
    return AddonCommission(id=id, business_member_id=7, addon_id=1, commission_amount=10,
                           commission_isPercentage=True, effective_from=effective_from or NOW + timedelta(days=days))


@pytest.fixture(autouse=True)
def _addon(addon_repo, business_guard):
    addon_repo.get_by_id.return_value = Addon(id=1, business_id=100, name="x", jotform_alias="x")
    business_guard.ensure_member_exist.return_value = Mock(id=7, business_id=100)


class TestHistory:
    def test_every_version_newest_first(self, service, commission_repo, user):
        commission_repo.get_history.return_value = [_commission(1, -30), _commission(3, +30), _commission(2, -1)]

        assert [c.id for c in service.get_commission_history(1, 7, user)] == [3, 2, 1]
        commission_repo.get_history.assert_called_once_with(7, 1)

    def test_a_member_without_version_gets_an_empty_list(self, service, user):
        assert service.get_commission_history(1, 7, user) == []

    def test_only_owner_or_admin(self, service, business_guard, user):
        business_guard.ensure_admin_or_owner.side_effect = BusinessError()

        with pytest.raises(BusinessError):
            service.get_commission_history(1, 7, user)

    def test_a_member_of_another_business_is_refused(self, service, business_guard, user):
        business_guard.ensure_member_exist.return_value = Mock(id=7, business_id=555)

        with pytest.raises(AddonError):
            service.get_commission_history(1, 7, user)


class TestDelete:
    def test_the_version_is_deleted(self, service, commission_repo, business_guard, user):
        commission_repo.get_by_id.return_value = _commission(5)

        service.delete_commission(5, user)

        business_guard.ensure_admin_or_owner.assert_called_once_with(100, user.id)
        commission_repo.delete.assert_called_once_with(5)

    def test_an_unknown_version_is_not_found(self, service, commission_repo, user):
        commission_repo.get_by_id.return_value = None

        with pytest.raises(CommissionNotFound, match="5"):
            service.delete_commission(5, user)

    def test_only_owner_or_admin(self, service, commission_repo, business_guard, user):
        commission_repo.get_by_id.return_value = _commission(5)
        business_guard.ensure_admin_or_owner.side_effect = BusinessError()

        with pytest.raises(BusinessError):
            service.delete_commission(5, user)
        commission_repo.delete.assert_not_called()


class TestDuplicateDate:
    def test_the_same_start_is_refused(self, service, commission_repo, user):
        commission_repo.get_history.return_value = [_commission(1)]

        with pytest.raises(CommissionDateTaken):
            service.create_commission(_commission(id=None), user)
        commission_repo.create.assert_not_called()

    @pytest.mark.parametrize("days", [-400, 400])
    def test_another_start_past_or_future_is_accepted(self, service, commission_repo, user, days):
        commission_repo.get_history.return_value = [_commission(1)]

        assert service.create_commission(_commission(id=None, days=days), user).effective_from == NOW + timedelta(days)

    def test_an_aware_date_is_stored_as_paris_time_and_collides(self, service, commission_repo, user):
        aware = datetime.fromisoformat("2027-01-01T00:00:00+00:00")

        created = service.create_commission(_commission(id=None, effective_from=aware), user)
        assert created.effective_from == datetime(2027, 1, 1, 1, 0)

        commission_repo.get_history.return_value = [_commission(1, effective_from=datetime(2027, 1, 1, 1, 0))]
        with pytest.raises(CommissionDateTaken):
            service.create_commission(_commission(id=None, effective_from=aware), user)
