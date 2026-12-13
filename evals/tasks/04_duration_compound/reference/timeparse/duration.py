import re

UNITS = {"h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int:
    """Parse durations like '45m', '10s', '1h30m' or '2h5m10s' into seconds."""
    text = text.strip().lower()
    if not re.fullmatch(r"(?:\d+[hms])+", text):
        raise ValueError(f"invalid duration: {text!r}")
    return sum(int(n) * UNITS[u] for n, u in re.findall(r"(\d+)([hms])", text))


def format_duration(seconds: int) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    parts = [f"{v}{u}" for v, u in ((h, "h"), (m, "m"), (s, "s")) if v]
    return "".join(parts) or "0s"
