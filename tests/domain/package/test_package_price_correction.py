"""A Price Correction fixes a package price version in place; deleting is only for versions no appointment uses."""
from datetime import datetime
from unittest.mock import Mock

import pytest

from app.domain.business.errors.business_errors import BusinessError
from app.domain.package.errors.package_errors import PackageError, PackagePriceDateTaken, PackagePriceInUse
from app.domain.package.guard.package_guard import PackageGuard
from app.domain.package.models.package_price import PackagePrice
from app.domain.package.service.package_service import PackageService

STARTED = datetime(2026, 9, 1)
LATER = datetime(2026, 10, 1)


def _stored(id=5, package_id=1, effective_from=STARTED):
    return PackagePrice(id=id, package_id=package_id, total_price=100, deposit_amount=30,
                        remaining_amount=70, effective_from=effective_from)


@pytest.fixture
def price_repo():
    repo = Mock()
    repo.get_package_price.side_effect = lambda package_price_id: _stored() if package_price_id == 5 else None
    repo.get_price_history.return_value = [_stored(id=6, effective_from=LATER), _stored()]
    repo.is_used_by_appointment.return_value = False
    repo.update.side_effect = lambda price, price_id: price
    repo.delete.return_value = True
    return repo


@pytest.fixture
def package_repo():
    repo = Mock()
    repo.get_package_by_id.return_value = Mock(id=1, business_id=100)
    return repo


@pytest.fixture
def business_guard():
    return Mock()


@pytest.fixture
def service(package_repo, price_repo, business_guard):
    return PackageService(
        package_repo=package_repo, price_repo=price_repo, member_repo=Mock(),
        business_guard=business_guard,
        packages_guard=PackageGuard(package_repo=package_repo, package_price_repo=price_repo),
    )


@pytest.fixture
def user():
    return Mock(id=9)


def _correct(service, user, id=5, total=120, deposit=40, remaining=80, effective_from=STARTED):
    return service.correct_price(id, total, deposit, remaining, effective_from, user)


class TestCorrectPrice:
    def test_fixes_the_amounts_and_date_in_place(self, service, price_repo, user):
        corrected = _correct(service, user, effective_from=datetime(2026, 9, 15))

        assert (corrected.id, corrected.total_price, corrected.deposit_amount, corrected.remaining_amount,
                corrected.effective_from) == (5, 120, 40, 80, datetime(2026, 9, 15))
        price_repo.update.assert_called_once()
        price_repo.create.assert_not_called()

    def test_package_is_kept(self, service, user):
        assert _correct(service, user).package_id == 1

    def test_unknown_price_is_rejected(self, service, price_repo, user):
        with pytest.raises(PackageError):
            _correct(service, user, id=999)
        price_repo.update.assert_not_called()

    def test_non_admin_is_rejected(self, service, business_guard, price_repo, user):
        business_guard.ensure_admin_or_owner.side_effect = BusinessError()

        with pytest.raises(BusinessError):
            _correct(service, user)
        business_guard.ensure_admin_or_owner.assert_called_with(100, 9)
        price_repo.update.assert_not_called()

    @pytest.mark.parametrize("total,deposit,remaining", [(100, 30, 60), (-1, 0, -1), (100, -10, 110), (100, 130, -30)])
    def test_invalid_amounts_are_rejected(self, service, price_repo, user, total, deposit, remaining):
        with pytest.raises(PackageError):
            _correct(service, user, total=total, deposit=deposit, remaining=remaining)
        price_repo.update.assert_not_called()

    def test_date_of_another_version_is_rejected(self, service, price_repo, user):
        with pytest.raises(PackagePriceDateTaken):
            _correct(service, user, effective_from=LATER)
        price_repo.update.assert_not_called()

    def test_keeping_its_own_date_is_fine(self, service, user):
        assert _correct(service, user, effective_from=STARTED).effective_from == STARTED

    def test_allowed_even_when_appointments_use_it(self, service, price_repo, user):
        price_repo.is_used_by_appointment.return_value = True

        assert _correct(service, user).total_price == 120


class TestDeletePrice:
    def test_unused_price_is_deleted(self, service, price_repo, user):
        assert service.delete_price(5, user) is True
        price_repo.delete.assert_called_once_with(5)

    def test_price_used_by_an_appointment_is_refused(self, service, price_repo, user):
        price_repo.is_used_by_appointment.return_value = True

        with pytest.raises(PackagePriceInUse):
            service.delete_price(5, user)
        price_repo.delete.assert_not_called()

    def test_unknown_price_is_rejected(self, service, price_repo, user):
        with pytest.raises(PackageError):
            service.delete_price(999, user)
        price_repo.delete.assert_not_called()

    def test_non_admin_is_rejected(self, service, business_guard, price_repo, user):
        business_guard.ensure_admin_or_owner.side_effect = BusinessError()

        with pytest.raises(BusinessError):
            service.delete_price(5, user)
        price_repo.delete.assert_not_called()
