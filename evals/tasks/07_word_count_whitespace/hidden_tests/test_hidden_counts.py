from textstats import word_count


def test_empty_text():
    assert word_count("") == 0
    assert word_count("   ") == 0


def test_mixed_whitespace():
    assert word_count("a  b\nc\td") == 4
    assert word_count("  padded  ") == 1
