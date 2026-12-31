from datetime import datetime

import pytest

from app.domain.business.models.member_commission import MemberCommission, package_commission


def _version(amount, is_percentage=True):
    return MemberCommission(business_member_id=1, package_id=1, commission_amount=amount,
                            commission_isPercentage=is_percentage, effective_from=datetime(2026, 1, 1))


@pytest.mark.parametrize("percent, price, deposit, amount", [
    (100, 200, 60, 140), (50, 200, 60, 70), (100, 200, 0, 200), (100, 200, None, 200), (100, 40, 60, 0),
])
def test_a_percentage_is_taken_on_the_price_minus_the_deposit(percent, price, deposit, amount):
    assert package_commission(_version(percent), price, deposit) == (percent, amount)


def test_a_flat_commission_ignores_the_deposit():
    assert package_commission(_version(120, is_percentage=False), 160, 50) == (None, 120)
