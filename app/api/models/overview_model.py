from datetime import date
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class _Read(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HeadlineRead(_Read):
    total_income: float
    deposit_income: float
    shooting_income: float
    addons_income: float
    booked_revenue: float
    appointments_made: int
    appointments_booked: int
    average_appointment_value: float
    photographer_share_total: float
    photographer_share_deposit: float
    photographer_share_shooting: float
    photographer_share_addons: float
    owner_share_total: Optional[float]
    owner_share_deposit: Optional[float]
    owner_share_shooting: Optional[float]
    owner_share_addons: Optional[float]


class HeadlineChangeRead(_Read):
    total_income: Optional[float]
    deposit_income: Optional[float]
    shooting_income: Optional[float]
    addons_income: Optional[float]
    booked_revenue: Optional[float]
    appointments_made: Optional[float]
    appointments_booked: Optional[float]
    average_appointment_value: Optional[float]
    photographer_share_total: Optional[float]
    photographer_share_deposit: Optional[float]
    photographer_share_shooting: Optional[float]
    photographer_share_addons: Optional[float]
    owner_share_total: Optional[float]
    owner_share_deposit: Optional[float]
    owner_share_shooting: Optional[float]
    owner_share_addons: Optional[float]


class ComparisonRead(_Read):
    previous_from: date
    previous_to: date
    previous: HeadlineRead
    change_percent: HeadlineChangeRead


class RevenueLineRead(_Read):
    id: Optional[int]
    name: Optional[str]
    revenue: float
    count: int


class ReferralSourceRead(_Read):
    source: Optional[str]
    count: int


class BusinessFiguresRead(_Read):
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
    top_addons: List[RevenueLineRead]
    revenue_by_package: List[RevenueLineRead]
    revenue_by_category: List[RevenueLineRead]
    referral_sources: List[ReferralSourceRead]
    unresolved_addons: int
    commissions_above_balance: int


class MemberRowRead(_Read):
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


class SeriesPointRead(_Read):
    start: date
    income: float
    deposit_income: float
    shooting_income: float
    addons_income: float


class BusinessOverviewRead(_Read):
    business_id: int
    my_member_id: int
    period_from: date
    period_to: date
    group_by: Optional[str]
    business: Optional[BusinessFiguresRead]
    members: List[MemberRowRead]
    comparison: Optional[ComparisonRead]
    series: Optional[List[SeriesPointRead]]
