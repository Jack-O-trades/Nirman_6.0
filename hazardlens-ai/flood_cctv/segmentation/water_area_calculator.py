"""Water pixel counting and dual-mode water-area ratio calculation.

Mode A (reference_normalized):
    water_area_score = (current_water_pixels / calibrated_max_water_pixels) * 100
Mode B (roi_based):
    water_area_ratio = (current_water_pixels / valid_ROI_pixels) * 100
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np

AnalysisMode = Literal["roi_based", "reference_normalized"]


@dataclass
class WaterAreaMetrics:
    """Exact pixel counts and percentage ratio for a single segmented frame."""

    analysis_mode: AnalysisMode
    water_pixel_count: int
    non_water_pixel_count: int
    valid_roi_pixel_count: int
    calibrated_max_water_pixels: int
    water_area_ratio: float


def calculate_water_area_metrics(
    binary_water_mask: np.ndarray,
    roi_mask: np.ndarray,
    analysis_mode: AnalysisMode = "roi_based",
    calibrated_max_water_pixels: int = 160000,
) -> WaterAreaMetrics:
    """Compute water/non-water pixel counts and water-area percentage."""
    if binary_water_mask.shape[:2] != roi_mask.shape[:2]:
        raise ValueError("binary_water_mask and roi_mask must have identical HxW dimensions.")

    valid_roi_pixels = int(np.count_nonzero(roi_mask > 0))
    water_pixels = int(np.count_nonzero((binary_water_mask > 0) & (roi_mask > 0)))
    non_water_pixels = max(0, valid_roi_pixels - water_pixels)

    if analysis_mode == "reference_normalized":
        if calibrated_max_water_pixels <= 0:
            raise ValueError("calibrated_max_water_pixels must be > 0 for reference_normalized mode.")
        ratio = (water_pixels / float(calibrated_max_water_pixels)) * 100.0
    elif analysis_mode == "roi_based":
        if valid_roi_pixels <= 0:
            raise ValueError("valid_roi_pixel_count must be > 0 for roi_based mode.")
        ratio = (water_pixels / float(valid_roi_pixels)) * 100.0
    else:
        raise ValueError(f"Unsupported analysis_mode: {analysis_mode}")

    ratio = round(min(100.0, max(0.0, ratio)), 2)
    return WaterAreaMetrics(
        analysis_mode=analysis_mode,
        water_pixel_count=water_pixels,
        non_water_pixel_count=non_water_pixels,
        valid_roi_pixel_count=valid_roi_pixels,
        calibrated_max_water_pixels=calibrated_max_water_pixels,
        water_area_ratio=ratio,
    )
