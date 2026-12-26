"""Time spans as pairs of integer UTC nanoseconds. Integers make comparisons exact and vectorized."""

import numpy as np
import pandas as pd

from .types import Event, Interval, QualityIssue

MINUTE = 60 * 10**9
HOUR = 60 * MINUTE

Span = tuple[int, int]


def nanoseconds(time: pd.Timestamp) -> int:
    return time.as_unit("ns").value


def timestamp(time: int) -> pd.Timestamp:
    return pd.Timestamp(time, tz="UTC")


def span_of(item: Interval | Event | QualityIssue) -> Span:
    return nanoseconds(item.start), nanoseconds(item.end)


def hours(spans: list[Span]) -> float:
    return sum(end - start for start, end in spans) / HOUR


def merge(spans: list[Span]) -> list[Span]:
    """Join spans that overlap or touch."""
    merged: list[Span] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def clip(spans: list[Span], limits: Span) -> list[Span]:
    clipped = [(max(start, limits[0]), min(end, limits[1])) for start, end in spans]
    return [(start, end) for start, end in clipped if start < end]


def partition(limits: Span, layers: list[tuple[str, list[Span]]], rest: str) -> dict[str, list[Span]]:
    """Give each moment to the first layer that covers it, and to `rest` when no layer does."""
    layers = [(name, clip(spans, limits)) for name, spans in layers]
    edges = np.unique([*limits, *(edge for _, spans in layers for span in spans for edge in span)])
    owner = np.full(len(edges) - 1, rest, dtype=object)
    # Later writes win, so the first layer is written last.
    for name, spans in reversed(layers):
        for start, end in spans:
            owner[np.searchsorted(edges, start) : np.searchsorted(edges, end)] = name

    pieces: dict[str, list[Span]] = {}
    for name, start, end in zip(owner, edges[:-1], edges[1:], strict=True):
        pieces.setdefault(name, []).append((int(start), int(end)))
    return {name: merge(spans) for name, spans in pieces.items()}
