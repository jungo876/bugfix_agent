from calendar_utils import merge_intervals, total_busy


def test_sorted_input():
    assert merge_intervals([[1, 3], [2, 6], [8, 10]]) == [[1, 6], [8, 10]]


def test_empty():
    assert merge_intervals([]) == []


def test_touching_intervals_merge():
    assert merge_intervals([[1, 2], [2, 3]]) == [[1, 3]]


def test_total_busy_sorted():
    assert total_busy([[0, 2], [1, 4]]) == 4
