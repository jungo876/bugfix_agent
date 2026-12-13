# Subscription "days remaining" always shows 0

The account page always says "0 days remaining". Tracked it down to
`datekit.days_between`:

```python
days_between("2024-01-01", "2024-03-01")   # 0, expected 60
```
