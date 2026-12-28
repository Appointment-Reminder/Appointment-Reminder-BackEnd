from dataclasses import dataclass
from typing import Optional


@dataclass
class AppointmentCorrection:
    """What the owner or an admin fixes on one appointment. None leaves the value to the calculation."""
    package_id: Optional[int] = None
    member_id: Optional[int] = None
    total_price: Optional[float] = None        # includes Add-ons
    deposit_amount: Optional[float] = None
    commission_amount: Optional[float] = None  # includes Add-ons; flat
