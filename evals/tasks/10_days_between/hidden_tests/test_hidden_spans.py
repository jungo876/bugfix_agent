from datetime import date

from datekit import days_between


def test_days_between():
    assert days_between("2024-01-01", "2024-03-01") == 60


def test_order_does_not_matter():
    assert days_between("2024-03-01", "2024-01-01") == 60


def test_across_year_boundary():
    assert days_between(date(2023, 12, 31), "2024-01-01") == 1
