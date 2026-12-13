from calendar_utils import merge_intervals, total_busy


def test_unsorted_input():
    assert merge_intervals([[8, 10], [1, 3], [2, 6]]) == [[1, 6], [8, 10]]


def test_contained_interval_out_of_order():
    assert merge_intervals([[5, 6], [1, 10]]) == [[1, 10]]


def test_tuples_out_of_order():
    assert merge_intervals([(3, 4), (1, 2)]) == [[1, 2], [3, 4]]


def test_total_busy_unsorted():
    assert total_busy([[5, 6], [1, 10]]) == 9
