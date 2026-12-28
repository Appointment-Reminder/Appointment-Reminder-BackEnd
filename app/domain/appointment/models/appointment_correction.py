from dataclasses import dataclass
from typing import List, Optional


@dataclass
class AddonLineCorrection:
    """One Add-on line the appointment must carry. None keeps (or, for a new line, calculates) the value."""
    addon_id: int
    quantity: Optional[int] = None  # a new line defaults to 1
    unit_price: Optional[float] = None
    unit_commission_amount: Optional[float] = None  # per unit, flat


@dataclass
class AppointmentCorrection:
    """What the owner or an admin fixes on one appointment. None leaves the value to the calculation."""
    package_id: Optional[int] = None
    member_id: Optional[int] = None
    total_price: Optional[float] = None        # includes Add-ons
    deposit_amount: Optional[float] = None
    commission_amount: Optional[float] = None  # includes Add-ons; flat
    addons: Optional[List[AddonLineCorrection]] = None  # the whole set of lines; None leaves them
