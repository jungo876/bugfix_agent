# Calendar shows overlapping busy blocks

The busy-time view sometimes shows overlapping blocks. When meetings come back
from the API out of order, `merge_intervals` doesn't merge them:

```python
merge_intervals([[8, 10], [1, 3], [2, 6]])
# -> [[8, 10], [1, 6]]     expected [[1, 6], [8, 10]]
```

The docstring promises a sorted, merged list regardless of input order.
