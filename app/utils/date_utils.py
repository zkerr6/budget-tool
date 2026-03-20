"""Date utilities — fiscal boundaries, period math."""

from datetime import date, timedelta


def month_start(d: date) -> date:
    """Return the first day of the month containing *d*."""
    return d.replace(day=1)


def month_end(d: date) -> date:
    """Return the last day of the month containing *d*."""
    if d.month == 12:
        return d.replace(day=31)
    return d.replace(month=d.month + 1, day=1) - timedelta(days=1)


def quarter_start(d: date) -> date:
    """Return the first day of the calendar quarter containing *d*."""
    q_month = ((d.month - 1) // 3) * 3 + 1
    return d.replace(month=q_month, day=1)


def year_start(d: date) -> date:
    """Return January 1 of the year containing *d*."""
    return d.replace(month=1, day=1)
