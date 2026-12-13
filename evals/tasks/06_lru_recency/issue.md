# Cache evicts hot keys

Our API cache keeps evicting the most frequently read entries. Repro:

```python
c = LRUCache(2)
c.put("a", 1)
c.put("b", 2)
c.get("a")       # "a" is now the most recently used
c.put("c", 3)    # should evict "b"
"a" in c         # False  <- "a" was evicted instead
```

Reading a key should count as using it.
