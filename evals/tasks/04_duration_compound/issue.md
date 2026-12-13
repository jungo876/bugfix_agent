# `parse_duration("1h30m")` returns 3600

Our timer CLI accepts durations like `1h30m`, but the timer fires after one hour.
`parse_duration("1h30m")` returns `3600` instead of `5400`. Same for `2h5m10s`.

It also silently accepts garbage: `parse_duration("5mx")` returns 300 instead of
raising `ValueError` like it does for `"abc"`. Units should be case-insensitive.
