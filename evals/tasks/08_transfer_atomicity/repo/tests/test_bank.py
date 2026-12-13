import pytest

from bank import Account, InsufficientFunds, transfer


def test_successful_transfer():
    a, b = Account("a", 100), Account("b", 5)
    transfer(a, b, 40)
    assert (a.balance, b.balance) == (60, 45)


def test_overdraft_withdraw_raises():
    with pytest.raises(InsufficientFunds):
        Account("a", 10).withdraw(11)


def test_negative_deposit_rejected():
    with pytest.raises(ValueError):
        Account("a").deposit(-1)
