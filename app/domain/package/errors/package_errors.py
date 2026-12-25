from app.domain.core.errors.errors import DomainError


class PackageError(DomainError):
    """Base class for package errors"""
    

class PackagePriceConflict(PackageError):
    """The request clashes with the current state of a package price (maps to 409)."""


class PackagePriceInUse(PackagePriceConflict):
    """An appointment is booked on this price, so it cannot be deleted."""


class PackagePriceDateTaken(PackagePriceConflict):
    """Another price version of the package already starts on this date."""
