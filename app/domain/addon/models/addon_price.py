from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from app.domain.addon.models.effective import in_effect_on, latest_in_effect, session_day


@dataclass
class AddonPrice:
    addon_id: int
    price: int
    effective_from: datetime
    id: Optional[int] = None


def price_in_effect(prices: Iterable[AddonPrice], at: datetime) -> Optional[AddonPrice]:
    """The latest price whose effective date has passed; None when there is none (no price, or only future-dated)."""
    return latest_in_effect(prices, at)


def price_for_session(prices: Iterable[AddonPrice], appointment_date: datetime) -> Optional[AddonPrice]:
    """What an Add-on costs on an appointment: the price of the session day, else the earliest one."""
    return in_effect_on(prices, session_day(appointment_date))
