# First page of search results skips items

Users report that the first few results never show up. Reproduced with:

```python
from pager import paginate
paginate(list(range(1, 11)), page=1, per_page=3)
# -> [4, 5, 6]   (expected [1, 2, 3])
```

The last page also comes back empty when it should contain the remaining items.
