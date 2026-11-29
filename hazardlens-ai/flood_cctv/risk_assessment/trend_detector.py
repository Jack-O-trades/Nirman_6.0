"""Water-area trend detector distinguishing sustained changes from noise."""

from typing import Literal, Sequence

TrendDirection = Literal["INCREASING", "DECREASING", "STABLE"]


def detect_water_trend(
    smoothed_ratios: Sequence[float],
    min_delta_percent: float = 1.2,
) -> TrendDirection:
    """Detect INCREASING, DECREASING, or STABLE trend from smoothed ratios."""
    if len(smoothed_ratios) < 2:
        return "STABLE"

    # Compare mean of second half vs first half to reject isolated frame spikes
    mid = max(1, len(smoothed_ratios) // 2)
    first_half = sum(smoothed_ratios[:mid]) / float(mid)
    second_half = sum(smoothed_ratios[mid:]) / float(len(smoothed_ratios) - mid)
    delta = second_half - first_half

    if delta >= min_delta_percent:
        return "INCREASING"
    if delta <= -min_delta_percent:
        return "DECREASING"
    return "STABLE"
