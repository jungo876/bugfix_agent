from pager import paginate

ITEMS = list(range(1, 11))


def test_first_page():
    assert paginate(ITEMS, page=1, per_page=3) == [1, 2, 3]


def test_middle_and_last_page():
    assert paginate(ITEMS, page=2, per_page=3) == [4, 5, 6]
    assert paginate(ITEMS, page=4, per_page=3) == [10]


def test_page_past_end_is_empty():
    assert paginate(ITEMS, page=5, per_page=3) == []
