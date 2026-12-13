from datetime import date, datetime


def to_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def days_between(a, b) -> int:
    """Whole days between two dates (order doesn't matter)."""
    delta = to_date(b) - to_date(a)
    return abs(delta.seconds // 86400)


def is_weekend(value) -> bool:
    return to_date(value).weekday() >= 5
