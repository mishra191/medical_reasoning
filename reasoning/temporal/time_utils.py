"""Time utility functions for temporal reasoning."""

from __future__ import annotations

from datetime import datetime, timedelta


def minutes_between(t1: datetime, t2: datetime) -> float:
    """Compute the number of minutes between two datetimes."""
    delta = (t2 - t1).total_seconds() / 60.0
    return delta


def hours_between(t1: datetime, t2: datetime) -> float:
    """Compute the number of hours between two datetimes."""
    return minutes_between(t1, t2) / 60.0


def is_within_window(
    event_time: datetime,
    reference_time: datetime,
    max_minutes: int,
    tolerance_minutes: float = 5.0,
) -> bool:
    """Check if event_time is within max_minutes of reference_time (with tolerance)."""
    delta = minutes_between(reference_time, event_time)
    return 0 <= delta <= (max_minutes + tolerance_minutes)


def format_duration(minutes: float) -> str:
    """Format a duration in minutes to a human-readable string."""
    if minutes < 60:
        return f"{minutes:.0f} min"
    hours = minutes / 60
    if hours < 24:
        remaining_min = minutes % 60
        if remaining_min > 0:
            return f"{int(hours)}h {int(remaining_min)}min"
        return f"{int(hours)}h"
    days = hours / 24
    return f"{days:.1f} days"
