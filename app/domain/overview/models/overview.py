from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


@dataclass
class Headline:
    """The headline figures compared with the previous period. Owner Shares are None unless the caller is the owner."""
    total_income: float = 0.0
    deposit_income: float = 0.0
    shooting_income: float = 0.0
    addons_income: float = 0.0
    booked_revenue: float = 0.0
    appointments_made: int = 0
    appointments_booked: int = 0
    average_appointment_value: float = 0.0
    photographer_share_total: float = 0.0
    photographer_share_deposit: float = 0.0
    photographer_share_shooting: float = 0.0
    photographer_share_addons: float = 0.0
    owner_share_total: Optional[float] = None
    owner_share_deposit: Optional[float] = None
    owner_share_shooting: Optional[float] = None
    owner_share_addons: Optional[float] = None


@dataclass
class HeadlineChange:
    """Percentage change of each headline figure, None where the previous value is 0."""
    total_income: Optional[float] = None
    deposit_income: Optional[float] = None
    shooting_income: Optional[float] = None
    addons_income: Optional[float] = None
    booked_revenue: Optional[float] = None
    appointments_made: Optional[float] = None
    appointments_booked: Optional[float] = None
    average_appointment_value: Optional[float] = None
    photographer_share_total: Optional[float] = None
    photographer_share_deposit: Optional[float] = None
    photographer_share_shooting: Optional[float] = None
    photographer_share_addons: Optional[float] = None
    owner_share_total: Optional[float] = None
    owner_share_deposit: Optional[float] = None
    owner_share_shooting: Optional[float] = None
    owner_share_addons: Optional[float] = None


@dataclass
class Comparison:
    previous_from: date
    previous_to: date
    previous: Headline
    change_percent: HeadlineChange


@dataclass
class RevenueLine:
    id: Optional[int]
    name: Optional[str]
    revenue: float
    count: int


@dataclass
class ReferralSourceLine:
    source: Optional[str]
    count: int


@dataclass
class BusinessFigures:
    """Owner Shares are None unless the caller is the owner."""
    total_income: float
    deposit_income: float
    shooting_income: float
    addons_income: float
    outstanding_balance: float
    booked_revenue: float
    shot_revenue: float
    appointments_made: int
    appointments_booked: int
    average_appointment_value: float
    photographer_share_total: float
    photographer_share_deposit: float
    photographer_share_shooting: float
    photographer_share_addons: float
    photographer_share_rate: Optional[float]
    owner_share_total: Optional[float]
    owner_share_deposit: Optional[float]
    owner_share_shooting: Optional[float]
    owner_share_addons: Optional[float]
    cancellation_rate: float
    addon_attach_rate: float
    top_addons: List[RevenueLine] = field(default_factory=list)
    revenue_by_package: List[RevenueLine] = field(default_factory=list)
    revenue_by_category: List[RevenueLine] = field(default_factory=list)
    referral_sources: List[ReferralSourceLine] = field(default_factory=list)
    unresolved_addons: int = 0
    commissions_above_balance: int = 0


@dataclass
class MemberRow:
    """One member's results. `member_id` is None on the Unassigned row. The rate is None when nothing was shot."""
    member_id: Optional[int]
    name: Optional[str]
    total_income: float
    deposit_income: float
    shooting_income: float
    addons_income: float
    booked_revenue: float
    shot_revenue: float
    appointments_made: int
    appointments_booked: int
    average_appointment_value: float
    photographer_share_total: float
    photographer_share_deposit: float
    photographer_share_shooting: float
    photographer_share_addons: float
    photographer_share_rate: Optional[float]
    cancellation_rate: float


@dataclass
class SeriesPoint:
    start: date
    income: float
    deposit_income: float
    shooting_income: float
    addons_income: float


@dataclass
class BusinessOverview:
    business_id: int
    my_member_id: int
    period_from: date
    period_to: date
    business: Optional[BusinessFigures]
    members: List[MemberRow]
    comparison: Optional[Comparison] = None
    series: Optional[List[SeriesPoint]] = None
    group_by: Optional[str] = None


@dataclass
class PackageLabel:
    name: str
    category_id: Optional[int]
    category_name: Optional[str]
