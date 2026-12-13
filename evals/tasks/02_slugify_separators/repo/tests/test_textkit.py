from textkit import slugify, snake_to_title


def test_simple_slug():
    assert slugify("Hello World") == "hello-world"


def test_accents_are_stripped():
    assert slugify("Cafe Creme") == "cafe-creme"
    assert slugify("Caf\u00e9") == "cafe"


def test_snake_to_title():
    assert snake_to_title("user_first_name") == "User First Name"
