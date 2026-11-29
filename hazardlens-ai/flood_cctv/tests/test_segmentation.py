"""Tests for binary water masks, ROI masking, and dual-mode water-area calculations."""

import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from preprocessing.camera_calibration import build_roi_mask, get_camera_calibration
from segmentation.mask_processor import clean_binary_water_mask
from segmentation.water_area_calculator import calculate_water_area_metrics


def test_synthetic_mask_pixel_counts_and_roi_ratio():
    h, w = 100, 100
    roi = np.zeros((h, w), dtype=np.uint8)
    roi[20:100, 0:100] = 1  # 8,000 valid ROI pixels

    raw_water = np.zeros((h, w), dtype=np.uint8)
    raw_water[0:20, 0:100] = 1   # Outside ROI (sky/banner) -> must be excluded
    raw_water[50:75, 0:80] = 1   # Inside ROI: 25 * 80 = 2,000 water pixels

    cleaned = clean_binary_water_mask(raw_water, roi, min_component_pixels=50)
    assert cleaned.shape == (h, w)
    assert set(np.unique(cleaned).tolist()).issubset({0, 1})

    metrics = calculate_water_area_metrics(cleaned, roi, analysis_mode="roi_based")
    assert metrics.valid_roi_pixel_count == 8000
    assert metrics.water_pixel_count == 2000
    assert metrics.non_water_pixel_count == 6000
    assert metrics.water_area_ratio == 25.0
    assert metrics.analysis_mode == "roi_based"


def test_reference_normalized_mode():
    roi = np.ones((100, 100), dtype=np.uint8)
    water = np.zeros((100, 100), dtype=np.uint8)
    water[0:30, 0:100] = 1  # 3,000 water pixels

    metrics = calculate_water_area_metrics(
        water,
        roi,
        analysis_mode="reference_normalized",
        calibrated_max_water_pixels=10000,
    )
    assert metrics.water_pixel_count == 3000
    assert metrics.water_area_ratio == 30.0
    assert metrics.analysis_mode == "reference_normalized"


def test_small_noise_component_removed():
    roi = np.ones((100, 100), dtype=np.uint8)
    raw = np.zeros((100, 100), dtype=np.uint8)
    raw[10:15, 10:15] = 1  # 25 pixels -> noise
    raw[40:60, 40:60] = 1  # 400 pixels -> real water

    cleaned = clean_binary_water_mask(raw, roi, min_component_pixels=100)
    assert int(np.count_nonzero(cleaned)) == 400


def test_camera_roi_excludes_top_banner():
    cal = get_camera_calibration("camera_001")
    roi = build_roi_mask(100, 100, cal)
    assert int(np.count_nonzero(roi[:10, :])) == 0
