from dataclasses import dataclass, field


def add_tag(tag, tags=None):
    """Return a tag list with `tag` appended (no duplicates)."""
    if tags is None:
        tags = []
    if tag not in tags:
        tags.append(tag)
    return tags


@dataclass
class Note:
    title: str
    tags: list = field(default_factory=list)

    def tag(self, t):
        self.tags = add_tag(t, self.tags)
        return self


def new_note(title, tag=None):
    note = Note(title)
    if tag:
        note.tags = add_tag(tag)
    return note
