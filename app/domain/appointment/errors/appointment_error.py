from app.domain.core.errors.errors import DomainError


class AppointmentError(DomainError):
    """Base class for all appointment errors"""


class InvalidCorrection(AppointmentError):
    """The correction asks for something impossible: nothing is changed."""


class InvalidBookedOn(AppointmentError):
    """The booked-on date is in the future."""


class InvalidPackagePrice(AppointmentError):
    """The price is not one of the chosen Package."""
