def merge_intervals(intervals):
    """Merge overlapping [start, end] intervals.

    Accepts intervals in any order; returns a new list sorted by start time.
    """
    merged = []
    for start, end in sorted(intervals, key=lambda iv: iv[0]):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def total_busy(intervals) -> int:
    return sum(end - start for start, end in merge_intervals(intervals))
