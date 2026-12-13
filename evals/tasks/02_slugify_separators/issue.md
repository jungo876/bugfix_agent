# Ugly URLs from slugify

Blog post URLs generated with `textkit.slugify` look broken:

```
slugify("Hello,  World!")  ->  "hello---world-"
```

Expected `hello-world`. Runs of punctuation/whitespace should become a single dash,
and slugs should never start or end with a dash.
