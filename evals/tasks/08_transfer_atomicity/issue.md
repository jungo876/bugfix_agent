# Money appears out of nowhere on failed transfers

When a transfer fails because the sender doesn't have enough money, the
recipient's balance still goes up. The sender's balance is unchanged and an
`InsufficientFunds` error is raised, so the bank just created money.

```python
alice, bob = Account("alice", 100), Account("bob", 0)
transfer(alice, bob, 500)   # raises InsufficientFunds (good)
bob.balance                 # 500  (should still be 0)
```
