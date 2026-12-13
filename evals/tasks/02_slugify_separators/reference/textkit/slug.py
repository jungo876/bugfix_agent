import re
import unicodedata


def slugify(text: str) -> str:
    """Turn arbitrary text into a URL-safe slug: lowercase ASCII words joined by '-'."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")
