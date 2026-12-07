def merge(intervals):
    """Merge overlapping intervals.

    `intervals` is a list of (start, end) tuples with start <= end, in any order.
    Return a new list of tuples sorted by start, where intervals that overlap
    or touch (one ends where the next starts) are merged into one.
    The input list must not be changed.

    >>> merge([(5, 7), (1, 3), (2, 4)])
    [(1, 4), (5, 7)]
    >>> merge([(1, 2), (2, 3)])
    [(1, 3)]
    """
    raise NotImplementedError
