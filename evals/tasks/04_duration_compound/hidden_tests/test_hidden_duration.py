import pytest

from timeparse import parse_duration


def test_compound():
    assert parse_duration("1h30m") == 5400
    assert parse_duration("2h5m10s") == 7510


def test_case_insensitive():
    assert parse_duration("1H30M") == 5400


@pytest.mark.parametrize("bad", ["5mx", "", "h", "1h 30x"])
def test_rejects_garbage(bad):
    with pytest.raises(ValueError):
        parse_duration(bad)
