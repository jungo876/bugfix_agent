import re

UNITS = {"h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> int:
    """Parse durations like '45m', '10s', '1h30m' or '2h5m10s' into seconds."""
    text = text.strip().lower()
    m = re.match(r"(\d+)([hms])", text)
    if not m:
        raise ValueError(f"invalid duration: {text!r}")
    return int(m.group(1)) * UNITS[m.group(2)]


def format_duration(seconds: int) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    parts = [f"{v}{u}" for v, u in ((h, "h"), (m, "m"), (s, "s")) if v]
    return "".join(parts) or "0s"
