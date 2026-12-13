# Tags leak between notes

After creating a few notes, every new note shows tags from notes created earlier:

```python
from notes import new_note
a = new_note("groceries", tag="home")
b = new_note("standup", tag="work")
b.tags   # ['home', 'work']  <- should be ['work']
a.tags   # also ['home', 'work']
```

Restarting the process "fixes" it until more notes are created.
