from dataclasses import dataclass
from typing import List, Optional


@dataclass
class AppointmentCorrection:
    """What the owner or an admin fixes on one appointment. None leaves the value to the calculation."""
    total_price: Optional[float] = None        # includes Add-ons
    deposit_amount: Optional[float] = None
    commission_amount: Optional[float] = None  # includes Add-ons; flat
