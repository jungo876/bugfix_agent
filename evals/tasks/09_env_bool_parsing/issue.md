# Can't turn features off with environment variables

Setting `ENABLE_BETA=false` (or `0`, `no`, `off`) in our deployment still turns the
beta feature ON. Only removing the variable entirely disables it.

Expected: `false/0/no/off` and an empty value mean False, `true/1/yes/on` mean True
(any capitalisation, surrounding whitespace ignored). An unrecognised value such as
`maybe` should raise `ValueError` instead of silently enabling the feature.
