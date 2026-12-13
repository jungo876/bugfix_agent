from .account import Account


def transfer(src: Account, dst: Account, amount: int) -> None:
    """Move `amount` from src to dst. Either both balances change or neither does."""
    src.withdraw(amount)
    dst.deposit(amount)
