import math


def total_pages(n_items: int, per_page: int) -> int:
    if per_page <= 0:
        raise ValueError("per_page must be positive")
    return max(1, math.ceil(n_items / per_page))


def paginate(items, page: int, per_page: int = 10):
    """Return the items on `page`. Pages are numbered from 1."""
    if per_page <= 0:
        raise ValueError("per_page must be positive")
    if page < 1:
        raise ValueError("page numbers start at 1")
    start = (page - 1) * per_page
    return list(items[start:start + per_page])
