from dataclasses import dataclass, field
from typing import Any, List


@dataclass
class SheetRow:
    """One row of the past-bookings sheet, with cell values as read: nothing is checked yet."""
    sheet_id: Any
    submission_date: Any
    appointment_date: Any
    addons: Any
    photographer: str
    client_first_name: str
    client_last_name: str
    client_email: Any
    client_phone: Any
    package: str
    price: Any  # without Add-ons
    photographer_share: Any
    owner_share: Any
    duration: Any
    deposit: Any
    referral_source: Any


@dataclass
class Rejection:
    sheet_id: Any
    reason: str


@dataclass
class ImportReport:
    """What the run did, or would do when `committed` is False."""
    committed: bool
    created: int = 0
    filled: int = 0    # matched an existing appointment and completed its contact details
    skipped: int = 0   # matched an existing appointment with nothing to complete
    rejected: List[Rejection] = field(default_factory=list)
