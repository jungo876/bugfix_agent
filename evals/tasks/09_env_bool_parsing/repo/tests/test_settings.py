from appconfig import get_bool, get_int, get_str


def test_bool_true(monkeypatch):
    monkeypatch.setenv("FLAG", "true")
    assert get_bool("FLAG") is True


def test_bool_default(monkeypatch):
    monkeypatch.delenv("FLAG", raising=False)
    assert get_bool("FLAG") is False
    assert get_bool("FLAG", default=True) is True


def test_int_and_str(monkeypatch):
    monkeypatch.setenv("PORT", "8080")
    assert get_int("PORT") == 8080
    assert get_str("NOPE", "x") == "x"
