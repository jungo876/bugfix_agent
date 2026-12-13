import pytest

from pager import page_label, paginate, total_pages


def test_total_pages():
    assert total_pages(25, 10) == 3
    assert total_pages(0, 10) == 1


def test_invalid_arguments():
    with pytest.raises(ValueError):
        paginate([1, 2, 3], page=1, per_page=0)
    with pytest.raises(ValueError):
        paginate([1, 2, 3], page=0)


def test_page_label():
    assert page_label(2, 5) == "Page 2 of 5"
