from datetime import time
from typing import Sequence


TimeRange = tuple[time, time]


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _as_time(value: int) -> time:
    return time(value // 60, value % 60)


def _merge(ranges: Sequence[TimeRange]) -> list[tuple[int, int]]:
    normalized = sorted(
        (_minutes(start), _minutes(end))
        for start, end in ranges
        if start < end
    )
    merged: list[tuple[int, int]] = []
    for start, end in normalized:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def common_intervals(
    member_ranges: Sequence[Sequence[TimeRange]],
) -> list[TimeRange]:
    if not member_ranges:
        return []

    common = _merge(member_ranges[0])
    for ranges in member_ranges[1:]:
        current = _merge(ranges)
        intersections: list[tuple[int, int]] = []
        left = right = 0
        while left < len(common) and right < len(current):
            start = max(common[left][0], current[right][0])
            end = min(common[left][1], current[right][1])
            if start < end:
                intersections.append((start, end))
            if common[left][1] < current[right][1]:
                left += 1
            else:
                right += 1
        common = intersections
        if not common:
            break

    return [(_as_time(start), _as_time(end)) for start, end in common]
