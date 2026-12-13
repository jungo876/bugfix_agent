import pytest

from appconfig import get_bool


@pytest.mark.parametrize("raw", ["false", "FALSE", "0", "no", "off", "", "  False "])
def test_false_values(monkeypatch, raw):
    monkeypatch.setenv("FLAG", raw)
    assert get_bool("FLAG", default=True) is False


@pytest.mark.parametrize("raw", ["true", "TRUE", "1", "yes", "on", " On "])
def test_true_values(monkeypatch, raw):
    monkeypatch.setenv("FLAG", raw)
    assert get_bool("FLAG") is True


def test_garbage_raises(monkeypatch):
    monkeypatch.setenv("FLAG", "maybe")
    with pytest.raises(ValueError):
        get_bool("FLAG")
