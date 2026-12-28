class DomainError(Exception):
    """Base class for domain level_errors"""


class NotFoundError(DomainError):
    """The targeted record does not exist (maps to 404)."""


class ConflictError(DomainError):
    """The request clashes with what is already stored (maps to 409)."""


class CommissionNotFound(NotFoundError):
    """No Commission version matches."""


class CommissionDateTaken(ConflictError):
    """Another Commission version already starts at that moment."""
