from datetime import date, datetime

from datekit import days_between, is_weekend, to_date


def test_to_date():
    assert to_date("2024-02-29") == date(2024, 2, 29)
    assert to_date(datetime(2024, 1, 2, 15, 30)) == date(2024, 1, 2)


def test_same_day():
    assert days_between("2024-05-05", "2024-05-05") == 0


def test_is_weekend():
    assert is_weekend("2024-06-01") is True
    assert is_weekend("2024-06-03") is False
