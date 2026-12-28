"""The arithmetic of an Appointment Correction. Everything is checked here, before anything is written.

The total price and Commission of an appointment are read as two parts: the Add-on lines, and the rest, which
is the Package's part. A correction works on each part and adds them up again.
"""
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import List, Optional

from app.domain.addon.models.addon import Addon
from app.domain.addon.models.addon_commission import commission_in_effect
from app.domain.addon.models.appointment_addon import (
    AppointmentAddon, snapshot_appointment_addon, with_commission, with_quantity)
from app.domain.addon.models.effective import in_effect_or_earliest
from app.domain.addon.port.addon_commission_repository_port import AddonCommissionRepositoryPort
from app.domain.addon.port.addon_price_repository_port import AddonPriceRepositoryPort
from app.domain.addon.port.addon_repository_port import AddonRepositoryPort
from app.domain.appointment.errors.appointment_error import InvalidCorrection
from app.domain.appointment.models.appointment_correction import AddonLineCorrection, AppointmentCorrection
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


@dataclass
class LineChanges:
    removed_ids: List[int] = field(default_factory=list)
    updated: List[AppointmentAddon] = field(default_factory=list)
    added: List[AppointmentAddon] = field(default_factory=list)


def _ensure_quantity(addon: Addon, quantity: int) -> None:
    if quantity < 1 or (not addon.has_quantity and quantity != 1):
        raise InvalidCorrection(f"Invalid quantity for the Add-on {addon.name}")


def _with_typed_values(line: AppointmentAddon, wanted: AddonLineCorrection) -> AppointmentAddon:
    if wanted.unit_price is not None:
        line = replace(line, unit_price=_money(wanted.unit_price))
    if wanted.unit_commission_amount is not None:
        line = replace(line, unit_commission_percent=None,
                       unit_commission_amount=_money(wanted.unit_commission_amount))
    return line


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
        addon_repo: AddonRepositoryPort,
        addon_price_repo: AddonPriceRepositoryPort,
    ):
        self.package_repo = package_repo
        self.package_price_repo = package_price_repo
        self.member_repo = member_repo
        self.addon_commission_repo = addon_commission_repo
        self.addon_repo = addon_repo
        self.addon_price_repo = addon_price_repo

    def correct(self, appointment: Appointment, lines: List[AppointmentAddon],
                correction: AppointmentCorrection) -> LineChanges:
        """Apply the correction to the appointment in memory; returns what happens to its Add-on lines.

        Rates are those in effect when the appointment was booked (its creation date), else the earliest.
        A typed amount always wins over the calculated one.
        """
        _ensure_amount(correction.total_price, "total price")
        _ensure_amount(correction.deposit_amount, "deposit")
        _ensure_amount(correction.commission_amount, "Commission")
        for line in correction.addons or []:
            _ensure_amount(line.unit_price, "Add-on unit price")
            _ensure_amount(line.unit_commission_amount, "Add-on unit Commission")

        booked_at = wall_clock(appointment.created_at)
        price = appointment.price_at_booking
        was_priced = price is not None
        package_price = None if price is None else price - _price_of(lines)
        commission = appointment.commission_amount_at_booking
        package_commission = None if commission is None else commission - _commission_of(lines)
        deposit = appointment.deposit_amount
        old_lines_duration = sum(line.duration_total for line in lines)

        # an unpriced appointment given its own Package again takes that Package's price
        package_changed = correction.package_id is not None and (
            correction.package_id != appointment.package_id or not was_priced)
        package = None
        if package_changed:
            package, version = self._new_package(appointment, correction, booked_at)
            appointment.package_id = package.id
            appointment.package_price_id = version.id if version else None
            if version:
                package_price, deposit = float(version.total_price), float(version.deposit_amount)

        member_changed = correction.member_id is not None and correction.member_id != appointment.member_id
        if member_changed:
            appointment.member_id = self._new_member(appointment, correction.member_id)
        lines, changes = self._correct_lines(appointment, lines, correction.addons, member_changed, booked_at)
        if changes.added and package_price is None and correction.total_price is None:
            raise InvalidCorrection("This appointment has no price: give it a Package or a total price first")

        lines_duration = sum(line.duration_total for line in lines)
        if package is not None and package.package_duration is not None:
            appointment.appointment_duration = package.package_duration + lines_duration
        elif lines_duration != old_lines_duration:
            appointment.appointment_duration = max(
                0, (appointment.appointment_duration or 0) + lines_duration - old_lines_duration)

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
        if total is not None and (typed or total != price) and deposit > total:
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
            # a Commission typed below the lines' own must not turn negative once they go
            appointment.commission_amount_at_booking = (
                None if unset else max(0.0, _money((package_commission or 0) + _commission_of(lines))))

        self._complete(appointment)
        return changes

    def _correct_lines(self, appointment: Appointment, lines: List[AppointmentAddon],
               desired: Optional[List[AddonLineCorrection]], member_changed: bool,
               booked_at: datetime) -> tuple[List[AppointmentAddon], LineChanges]:
        """The lines the appointment ends up with, and how that differs from the ones it has."""
        changes = LineChanges()
        current = {line.addon_id: line for line in lines}
        if desired is None:
            desired = [AddonLineCorrection(addon_id) for addon_id in current]
        wanted_ids = [wanted.addon_id for wanted in desired]
        if len(set(wanted_ids)) != len(wanted_ids):
            raise InvalidCorrection("An Add-on is listed twice")
        changes.removed_ids = [line.id for addon_id, line in current.items() 
                               if addon_id not in wanted_ids and line.id is not None]

        result = []
        for wanted in desired:
            line = current.get(wanted.addon_id)
            if line is None:
                line = self._new_line(appointment, wanted, booked_at)
                changes.added.append(line)
            else:
                updated = self._corrected_line(appointment, line, wanted, member_changed, booked_at)
                if updated != line:
                    changes.updated.append(updated)
                line = updated
            result.append(line)
        return result, changes

    def _corrected_line(self, appointment: Appointment, line: AppointmentAddon, wanted: AddonLineCorrection,
                        member_changed: bool, booked_at: datetime) -> AppointmentAddon:
        """An existing line keeps its frozen unit values unless typed, or the member changed."""
        if member_changed and appointment.member_id is not None:
            line = self._recommissioned(line, appointment.member_id, booked_at)
        quantity = line.quantity if wanted.quantity is None else wanted.quantity
        if quantity != line.quantity:
            _ensure_quantity(self._business_addon(appointment, line.addon_id), quantity)
        return with_quantity(_with_typed_values(line, wanted), quantity)

    def _new_line(self, appointment: Appointment, wanted: AddonLineCorrection,
                  booked_at: datetime) -> AppointmentAddon:
        addon = self._business_addon(appointment, wanted.addon_id)
        if addon.category_id is not None:
            package = (None if appointment.package_id is None
                       else self.package_repo.get_package_by_id(appointment.package_id))
            if package is None or package.category_id != addon.category_id:
                raise InvalidCorrection(f"The Add-on {addon.name} is not offered with this Package")
        quantity = 1 if wanted.quantity is None else wanted.quantity
        _ensure_quantity(addon, quantity)
        version = in_effect_or_earliest(self.addon_price_repo.get_history(wanted.addon_id), booked_at)
        if version is None:
            raise InvalidCorrection(f"The Add-on {addon.name} has no price")

        line = snapshot_appointment_addon(addon, version, None, quantity=quantity)
        line.appointment_id = appointment.id
        if appointment.member_id is not None:
            line = self._recommissioned(line, appointment.member_id, booked_at)
        return with_quantity(_with_typed_values(line, wanted), quantity)

    def _business_addon(self, appointment: Appointment, addon_id: int) -> Addon:
        addon = self.addon_repo.get_by_id(addon_id)
        if addon is None or addon.business_id != appointment.business_id:
            raise InvalidCorrection("This Add-on is not one of the business")
        return addon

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
