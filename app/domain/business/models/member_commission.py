from datetime import datetime
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen= True)
class MemberCommission:
    business_member_id: int
    package_id: int
    commission_amount: int
    commission_isPercentage: bool
    effective_from: datetime
    id: Optional[int] = None


def is_valid_commission(amount: float, is_percentage: bool) -> bool:
    return amount >= 0 and not (is_percentage and amount > 100)


def package_commission(
    version: Optional[MemberCommission], package_price: float, deposit: Optional[float]
) -> Tuple[Optional[float], float]:
    """The (percent, amount) the version yields on a Package price. No version means a flat 0.

    A percentage is taken on the price minus the deposit, which stays with the business owner.
    """
    if version is None:
        return None, 0.0
    if version.commission_isPercentage:
        balance = max(0.0, package_price - (deposit or 0.0))
        return float(version.commission_amount), round(balance * version.commission_amount / 100, 2)
    return None, float(version.commission_amount)
