from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from app.domain.addon.models.effective import in_effect_on, latest_in_effect, session_day


@dataclass(frozen=True)
class AddonCommission:
    business_member_id: int
    addon_id: int
    commission_amount: int
    commission_isPercentage: bool
    effective_from: datetime
    id: Optional[int] = None


def _no_commission(member_id: int, addon_id: int, at: datetime) -> AddonCommission:
    return AddonCommission(
        business_member_id=member_id, addon_id=addon_id,
        commission_amount=0, commission_isPercentage=False, effective_from=at,
    )


def commission_in_effect(
    history: Iterable[AddonCommission], member_id: int, addon_id: int, at: datetime
) -> AddonCommission:
    """The commission in effect, or a flat 0 when the member has no row for the add-on yet."""
    return latest_in_effect(history, at) or _no_commission(member_id, addon_id, at)


def commission_for_session(
    history: Iterable[AddonCommission], member_id: int, addon_id: int, appointment_date: datetime
) -> AddonCommission:
    """What the member earns on an appointment: the Commission of the session day, else the earliest one,
    or a flat 0 when they have none for the add-on."""
    return in_effect_on(history, session_day(appointment_date)) or _no_commission(member_id, addon_id, appointment_date)
