def word_count(text: str) -> int:
    """Number of whitespace-separated words."""
    return len(text.split(" "))


def char_count(text: str, include_spaces: bool = True) -> int:
    return len(text) if include_spaces else len("".join(text.split()))


def average_word_length(text: str) -> float:
    words = text.split()
    return sum(len(w) for w in words) / len(words) if words else 0.0
