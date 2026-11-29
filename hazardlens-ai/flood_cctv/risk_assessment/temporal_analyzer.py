"""Temporal flood analyzer for sampled CCTV video frames."""

from dataclasses import dataclass, asdict
from typing import Any, Dict, List

from risk_assessment.trend_detector import TrendDirection, detect_water_trend


@dataclass
class TemporalFramePoint:
    """Per-frame temporal record."""

    frame_index: int
    timestamp_seconds: float
    raw_water_area_ratio: float
    smoothed_water_area_ratio: float
    hazard_level: str


@dataclass
class TemporalAnalysisSummary:
    """Aggregated temporal water dynamics across a CCTV clip."""

    current_water_area_ratio: float
    previous_water_area_ratio: float
    rate_of_change_per_sec: float
    rolling_average_ratio: float
    trend: TrendDirection
    elevated_duration_seconds: float
    hazard_transitions: List[Dict[str, Any]]
    timeline: List[Dict[str, Any]]


def analyze_temporal_series(
    points: List[Dict[str, Any]],
    window_size: int = 3,
) -> TemporalAnalysisSummary:
    """Smooth water-area ratios and compute rate of change, trend, and transitions."""
    if not points:
        raise ValueError("Cannot run temporal analysis on an empty frame series.")

    raw_ratios = [float(p["water_area_ratio"]) for p in points]
    smoothed: List[float] = []
    for i in range(len(raw_ratios)):
        start = max(0, i - window_size + 1)
        window = raw_ratios[start : i + 1]
        smoothed.append(round(sum(window) / float(len(window)), 2))

    current_ratio = smoothed[-1]
    previous_ratio = smoothed[-2] if len(smoothed) >= 2 else smoothed[-1]

    dt = 0.0
    if len(points) >= 2:
        dt = float(points[-1]["timestamp_seconds"]) - float(points[0]["timestamp_seconds"])
    rate_per_sec = round((current_ratio - smoothed[0]) / dt, 3) if dt > 0 else 0.0
    rolling_avg = round(sum(smoothed) / float(len(smoothed)), 2)
    trend = detect_water_trend(smoothed)

    elevated_duration = 0.0
    transitions: List[Dict[str, Any]] = []
    timeline: List[Dict[str, Any]] = []

    prev_level = None
    for idx, pt in enumerate(points):
        lvl = str(pt["hazard_level"])
        if idx > 0 and lvl != "NORMAL":
            elevated_duration += max(
                0.0,
                float(pt["timestamp_seconds"]) - float(points[idx - 1]["timestamp_seconds"]),
            )
        if prev_level is not None and lvl != prev_level:
            transitions.append(
                {
                    "timestamp_seconds": float(pt["timestamp_seconds"]),
                    "from_level": prev_level,
                    "to_level": lvl,
                }
            )
        prev_level = lvl
        timeline.append(
            asdict(
                TemporalFramePoint(
                    frame_index=int(pt["frame_index"]),
                    timestamp_seconds=float(pt["timestamp_seconds"]),
                    raw_water_area_ratio=raw_ratios[idx],
                    smoothed_water_area_ratio=smoothed[idx],
                    hazard_level=lvl,
                )
            )
        )

    return TemporalAnalysisSummary(
        current_water_area_ratio=current_ratio,
        previous_water_area_ratio=previous_ratio,
        rate_of_change_per_sec=rate_per_sec,
        rolling_average_ratio=rolling_avg,
        trend=trend,
        elevated_duration_seconds=round(elevated_duration, 2),
        hazard_transitions=transitions,
        timeline=timeline,
    )
