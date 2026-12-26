"""Reduce the number of chart points without hiding short peaks."""

import numpy as np
import pandas as pd

Point = tuple[int, float | None]


def thin(
    times: pd.DatetimeIndex, values: np.ndarray, usable: np.ndarray, max_points: int, *, breaks: bool
) -> list[Point]:
    """Keep the lowest and highest value of each time bucket, so a short peak stays visible.

    With `breaks`, a null point marks missing or unusable values, so a chart does not draw a line across them.
    """
    if not usable.any():
        return []
    ms = times.as_unit("ms").asi8
    steps = np.diff(ms, prepend=ms[0])
    typical_step = np.median(steps[1:]) if len(ms) > 1 else 0
    section = np.cumsum((steps > 2.5 * typical_step) | ~usable)
    ms, values, section = ms[usable], values[usable], section[usable]

    keep = np.arange(len(ms))
    if len(ms) > max_points:
        bucket = (ms - ms[0]) * (max_points // 2) // (ms[-1] - ms[0] + 1)
        by_value = np.lexsort((values, bucket))
        first_in_bucket = np.flatnonzero(np.diff(bucket[by_value], prepend=-1))
        last_in_bucket = np.append(first_in_bucket[1:], len(ms)) - 1
        keep = np.unique(by_value[np.concatenate([first_in_bucket, last_in_bucket])])

    points: list[Point] = []
    previous_time, previous_part = int(ms[keep[0]]), section[keep[0]]
    # Lists, because a loop reads single values from a NumPy array slowly.
    for time, value, part in zip(*(array[keep].tolist() for array in (ms, values, section)), strict=True):
        if breaks and part != previous_part:
            points.append(((previous_time + time) // 2, None))
        points.append((time, value))
        previous_time, previous_part = time, part
    return points
