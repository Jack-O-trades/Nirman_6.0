"""Tests for 5-tier YAML hazard classification boundaries and temporal trend detection."""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from risk_assessment.risk_classifier import classify_flood_hazard
from risk_assessment.temporal_analyzer import analyze_temporal_series


@pytest.mark.parametrize(
    "score,expected",
    [
        (0.0, "NORMAL"),
        (13.99, "NORMAL"),
        (14.0, "ATTENTION"),
        (20.99, "ATTENTION"),
        (21.0, "CAUTION"),
        (27.99, "CAUTION"),
        (28.0, "WARNING"),
        (34.99, "WARNING"),
        (35.0, "ALERT"),
        (80.0, "ALERT"),
    ],
)
def test_hazard_threshold_boundaries(score, expected):
    res = classify_flood_hazard(score, camera_id="camera_001")
    assert res.hazard_level == expected
    assert "not an official" in res.warning.lower()


def test_camera_specific_threshold_override():
    # camera_002 shifts Alert threshold to 33.0%
    res = classify_flood_hazard(33.5, camera_id="camera_002")
    assert res.hazard_level == "ALERT"


def test_temporal_increasing_and_decreasing_trends():
    inc_points = [
        {"frame_index": 0, "timestamp_seconds": 0.0, "water_area_ratio": 10.0, "hazard_level": "NORMAL"},
        {"frame_index": 30, "timestamp_seconds": 1.0, "water_area_ratio": 16.0, "hazard_level": "ATTENTION"},
        {"frame_index": 60, "timestamp_seconds": 2.0, "water_area_ratio": 24.0, "hazard_level": "CAUTION"},
        {"frame_index": 90, "timestamp_seconds": 3.0, "water_area_ratio": 32.0, "hazard_level": "WARNING"},
    ]
    summary = analyze_temporal_series(inc_points)
    assert summary.trend == "INCREASING"
    assert len(summary.hazard_transitions) == 3
    assert summary.elevated_duration_seconds > 0

    dec_points = list(reversed([
        {"frame_index": i * 30, "timestamp_seconds": float(3 - i), "water_area_ratio": v, "hazard_level": "NORMAL"}
        for i, v in enumerate([10.0, 18.0, 26.0, 34.0])
    ]))
    # Ensure ascending timestamps
    for idx, p in enumerate(dec_points):
        p["timestamp_seconds"] = float(idx)
    dec_summary = analyze_temporal_series(dec_points)
    assert dec_summary.trend == "DECREASING"
