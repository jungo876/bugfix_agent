from textstats import average_word_length, char_count, word_count


def test_word_count_simple():
    assert word_count("the quick brown fox") == 4


def test_char_count():
    assert char_count("a b") == 3
    assert char_count("a b", include_spaces=False) == 2


def test_average_word_length():
    assert average_word_length("ab abcd") == 3.0
    assert average_word_length("") == 0.0
