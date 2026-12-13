import pytest

from bank import Account, InsufficientFunds, transfer


def test_failed_transfer_changes_nothing():
    alice, bob = Account("alice", 100), Account("bob", 0)
    with pytest.raises(InsufficientFunds):
        transfer(alice, bob, 500)
    assert alice.balance == 100
    assert bob.balance == 0


def test_invalid_amount_changes_nothing():
    alice, bob = Account("alice", 100), Account("bob", 0)
    with pytest.raises(ValueError):
        transfer(alice, bob, -5)
    assert (alice.balance, bob.balance) == (100, 0)
