"""The arithmetic of an Appointment Correction. Everything is checked here, before anything is written."""
from typing import List, Optional

from app.domain.addon.models.appointment_addon import AppointmentAddon
from app.domain.appointment.errors.appointment_error import InvalidCorrection
from app.domain.appointment.models.appointment_correction import AppointmentCorrection
from app.domain.appointment.models.appointment_model import Appointment
from app.domain.appointment.models.appointment_state_machine import AppointmentEvent, AppointmentStatus


def _money(value: float) -> float:
    return round(value, 2)


def _ensure_amount(value: Optional[float], label: str) -> None:
    if value is not None and not 0 <= value < float("inf"):
        raise InvalidCorrection(f"The {label} must be zero or more")


class AppointmentCorrector:
    def correct(self, appointment: Appointment, lines: List[AppointmentAddon],
                correction: AppointmentCorrection) -> None:
        """Apply the correction to the appointment in memory."""
        _ensure_amount(correction.total_price, "total price")
        _ensure_amount(correction.deposit_amount, "deposit")
        _ensure_amount(correction.commission_amount, "Commission")

        self._price(appointment, lines, correction)
        if correction.commission_amount is not None:
            appointment.commission_amount_at_booking = _money(correction.commission_amount)
            appointment.commission_percent_at_booking = None
        self._complete(appointment)

    @staticmethod
    def _price(appointment: Appointment, lines: List[AppointmentAddon], correction: AppointmentCorrection) -> None:
        total = appointment.price_at_booking
        if correction.total_price is not None:
            total = _money(correction.total_price)
            if total < _money(sum(line.price_total for line in lines)):
                raise InvalidCorrection("The total price cannot be below the price of the Add-ons")

        deposit = appointment.deposit_amount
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

    @staticmethod
    def _complete(appointment: Appointment) -> None:
        """A needs_assignment appointment that now has everything joins the normal flow."""
        resolved = None not in (appointment.package_id, appointment.price_at_booking, appointment.member_id)
        if resolved and AppointmentStatus(appointment.status) == AppointmentStatus.NEEDS_ASSIGNMENT:
            appointment.handle(AppointmentEvent.ASSIGN)
