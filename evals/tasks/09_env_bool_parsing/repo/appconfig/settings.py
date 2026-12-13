import os


def get_str(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def get_int(name: str, default: int = 0) -> int:
    raw = os.environ.get(name)
    return default if raw is None else int(raw)


def get_bool(name: str, default: bool = False) -> bool:
    """Read a boolean flag from the environment."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return bool(raw)
