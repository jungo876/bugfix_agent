from notes import Note, add_tag


def test_add_tag_to_existing_list():
    assert add_tag("a", ["b"]) == ["b", "a"]


def test_no_duplicates():
    assert add_tag("a", ["a"]) == ["a"]


def test_note_tag_chaining():
    n = Note("todo").tag("x").tag("y")
    assert n.tags == ["x", "y"]
