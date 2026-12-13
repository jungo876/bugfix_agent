import pytest

from timeparse import format_duration, parse_duration


def test_single_units():
    assert parse_duration("45m") == 2700
    assert parse_duration("10s") == 10
    assert parse_duration("2h") == 7200


def test_invalid():
    with pytest.raises(ValueError):
        parse_duration("abc")


def test_format():
    assert format_duration(5400) == "1h30m"
    assert format_duration(0) == "0s"
