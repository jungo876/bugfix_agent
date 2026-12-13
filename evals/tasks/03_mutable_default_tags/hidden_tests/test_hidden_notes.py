from notes import add_tag, new_note


def test_notes_do_not_share_tags():
    a = new_note("groceries", tag="home")
    b = new_note("standup", tag="work")
    assert a.tags == ["home"]
    assert b.tags == ["work"]


def test_default_list_is_fresh_each_call():
    assert add_tag("x") == ["x"]
    assert add_tag("y") == ["y"]
