"""The arithmetic of an Appointment Correction. Everything is checked here, before anything is written.

The total price and Commission of an appointment are read as two parts: the Add-on lines, and the rest, which
is the Package's part. A correction works on each part and adds them up again.
"""
from datetime import datetime
from typing import List, Optional

from app.domain.addon.models.addon_commission import commission_in_effect
from app.domain.addon.models.appointment_addon import AppointmentAddon, with_commission
from app.domain.addon.models.effective import in_effect_or_earliest
from app.domain.addon.port.addon_commission_repository_port import AddonCommissionRepositoryPort
from app.domain.appointment.errors.appointment_error import InvalidCorrection
from app.domain.appointment.models.appointment_correction import AppointmentCorrection
from app.domain.appointment.models.appointment_model import Appointment
from app.domain.appointment.models.appointment_state_machine import AppointmentEvent, AppointmentStatus
from app.domain.business.port.business_member_repository_port import BusinessMemberRepositoryPort
from app.domain.core.paris_time import wall_clock
from app.domain.package.models.package import Package
from app.domain.package.models.package_price import PackagePrice
from app.domain.package.port.package_price_repository_port import PackagePriceRepositoryPort
from app.domain.package.port.package_repository_port import PackageRepositoryPort


def _money(value: float) -> float:
    return round(value, 2)


def _ensure_amount(value: Optional[float], label: str) -> None:
    if value is not None and not 0 <= value < float("inf"):
        raise InvalidCorrection(f"The {label} must be zero or more")


def _price_of(lines: List[AppointmentAddon]) -> float:
    return sum(line.price_total for line in lines)


def _commission_of(lines: List[AppointmentAddon]) -> float:
    return sum(line.commission_total or 0 for line in lines)


class AppointmentCorrector:
    def __init__(
        self,
        package_repo: PackageRepositoryPort,
        package_price_repo: PackagePriceRepositoryPort,
        member_repo: BusinessMemberRepositoryPort,
        addon_commission_repo: AddonCommissionRepositoryPort,
    ):
        self.package_repo = package_repo
        self.package_price_repo = package_price_repo
        self.member_repo = member_repo
        self.addon_commission_repo = addon_commission_repo

    def correct(self, appointment: Appointment, lines: List[AppointmentAddon],
                correction: AppointmentCorrection) -> List[AppointmentAddon]:
        """Apply the correction to the appointment in memory; returns the lines it changed.

        Rates are those in effect when the appointment was booked (its creation date), else the earliest.
        A typed amount always wins over the calculated one.
        """
        _ensure_amount(correction.total_price, "total price")
        _ensure_amount(correction.deposit_amount, "deposit")
        _ensure_amount(correction.commission_amount, "Commission")

        booked_at = wall_clock(appointment.created_at)
        price = appointment.price_at_booking
        was_priced = price is not None
        package_price = None if price is None else price - _price_of(lines)
        commission = appointment.commission_amount_at_booking
        package_commission = None if commission is None else commission - _commission_of(lines)
        deposit = appointment.deposit_amount

        # an unpriced appointment given its own Package again takes that Package's price
        package_changed = correction.package_id is not None and (
            correction.package_id != appointment.package_id or not was_priced)
        if package_changed:
            package, version = self._new_package(appointment, correction, booked_at)
            appointment.package_id = package.id
            appointment.package_price_id = version.id if version else None
            if version:
                package_price, deposit = float(version.total_price), float(version.deposit_amount)
            if package.package_duration is not None:
                appointment.appointment_duration = package.package_duration + sum(l.duration_total for l in lines)

        member_changed = correction.member_id is not None and correction.member_id != appointment.member_id
        changed_lines: List[AppointmentAddon] = []
        if member_changed:
            appointment.member_id = self._new_member(appointment, correction.member_id)
            changed_lines = lines = [self._recommissioned(line, appointment.member_id, booked_at) for line in lines]

        total = None if package_price is None else _money(package_price + _price_of(lines))
        if correction.total_price is not None:
            total = _money(correction.total_price)
            if total < _money(_price_of(lines)):
                raise InvalidCorrection("The total price cannot be below the price of the Add-ons")

        if correction.deposit_amount is not None:
            deposit = _money(correction.deposit_amount)
        if total is not None and deposit is None:
            deposit = 0.0
        typed = correction.total_price is not None or correction.deposit_amount is not None
        if typed and total is not None and deposit > total:
            raise InvalidCorrection("The deposit cannot be above the total price")
        appointment.price_at_booking = total
        appointment.deposit_amount = deposit
        appointment.remaining_amount = None if total is None else _money(total - deposit)

        if correction.commission_amount is not None:
            appointment.commission_amount_at_booking = _money(correction.commission_amount)
            appointment.commission_percent_at_booking = None
        else:
            if package_changed or member_changed or (not was_priced and total is not None):
                part = None if total is None else total - _price_of(lines)
                package_commission, appointment.commission_percent_at_booking = self._package_commission(
                    appointment, part, booked_at)
            unset = package_commission is None and all(line.commission_total is None for line in lines)
            appointment.commission_amount_at_booking = (
                None if unset else _money((package_commission or 0) + _commission_of(lines)))

        self._complete(appointment)
        return changed_lines

    def _new_package(self, appointment: Appointment, correction: AppointmentCorrection,
                     booked_at: datetime) -> tuple[Package, Optional[PackagePrice]]:
        package = self.package_repo.get_package_by_id(correction.package_id)
        if package is None or package.business_id != appointment.business_id:
            raise InvalidCorrection("This Package is not one of the business")
        version = in_effect_or_earliest(self.package_price_repo.get_price_history(package.id), booked_at)
        if version is None and correction.total_price is None:
            raise InvalidCorrection("This Package has no price: type the total price")
        return package, version

    def _new_member(self, appointment: Appointment, member_id: int) -> int:
        member = self.member_repo.get_member_by_id(member_id)
        if member is None or member.business_id != appointment.business_id:
            raise InvalidCorrection("This member is not an active member of the business")
        return member.id

    def _recommissioned(self, line: AppointmentAddon, member_id: int, booked_at: datetime) -> AppointmentAddon:
        history = list(self.addon_commission_repo.get_history(member_id, line.addon_id))
        rate = in_effect_or_earliest(history, booked_at)
        # without any rate the member earns a flat 0
        return with_commission(line, rate or commission_in_effect([], member_id, line.addon_id, booked_at))

    def _package_commission(self, appointment: Appointment, package_price: Optional[float],
                            booked_at: datetime) -> tuple[Optional[float], Optional[float]]:
        """(amount, percentage) the member earns on the Package's part of the price; unset without both."""
        if appointment.member_id is None or package_price is None:
            return None, None
        rate = None
        if appointment.package_id is not None:
            history = self.member_repo.get_commission_history(appointment.member_id, appointment.package_id)
            rate = in_effect_or_earliest(history or [], booked_at)
        if rate is None:
            return 0.0, None
        if rate.commission_isPercentage:
            return package_price * rate.commission_amount / 100, float(rate.commission_amount)
        return float(rate.commission_amount), None

    @staticmethod
    def _complete(appointment: Appointment) -> None:
        """A needs_assignment appointment that now has everything joins the normal flow."""
        resolved = None not in (appointment.package_id, appointment.price_at_booking, appointment.member_id)
        if resolved and AppointmentStatus(appointment.status) == AppointmentStatus.NEEDS_ASSIGNMENT:
            appointment.handle(AppointmentEvent.ASSIGN)
