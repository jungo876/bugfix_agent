from textkit import slugify


def test_collapses_runs():
    assert slugify("Hello,  World!") == "hello-world"


def test_strips_edges():
    assert slugify("  --Python 3.12 released--  ") == "python-3-12-released"


def test_only_symbols():
    assert slugify("!!!") == ""
