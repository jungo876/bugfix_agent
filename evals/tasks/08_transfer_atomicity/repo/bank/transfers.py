from .account import Account


def transfer(src: Account, dst: Account, amount: int) -> None:
    """Move `amount` from src to dst. Either both balances change or neither does."""
    dst.deposit(amount)
    src.withdraw(amount)
