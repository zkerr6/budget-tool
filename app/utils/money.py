"""Money formatting utilities. All values are integer cents internally."""

from decimal import Decimal


def format_cents(amount_cents: int) -> str:
    """Format an integer cents value as a dollar string.

    Args:
        amount_cents: Amount in cents (e.g. 1599 for $15.99).

    Returns:
        Formatted string like "$15.99" or "-$15.99".
    """
    sign = "-" if amount_cents < 0 else ""
    abs_cents = abs(amount_cents)
    dollars = abs_cents // 100
    cents = abs_cents % 100
    return f"{sign}${dollars:,}.{cents:02d}"


def cents_to_decimal(amount_cents: int) -> Decimal:
    """Convert integer cents to Decimal for display math only.

    Use this for computing percentages or chart labels.
    Never store the result — convert back to int cents for persistence.
    """
    return Decimal(amount_cents) / Decimal(100)
