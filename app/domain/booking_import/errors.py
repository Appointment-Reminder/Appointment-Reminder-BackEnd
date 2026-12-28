from app.domain.core.errors.errors import DomainError


class ImportSetupError(DomainError):
    """The run itself is set up wrong (unknown business member...): nothing is imported."""


class RowRejected(DomainError):
    """One sheet row cannot be placed. The message is the reason shown in the report."""
