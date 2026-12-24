"""Domain-specific exceptions for the price-independent energy engine."""


class EnergyDomainError(ValueError):
    """Base error for invalid physical inputs or infeasible cell designs."""


class DomainValidationError(EnergyDomainError):
    """Raised when an input violates a physical constraint (e.g., negative thickness)."""


class InfeasibleGeometryError(EnergyDomainError):
    """Raised when the electrode stack cannot physically fit inside the cell casing."""
