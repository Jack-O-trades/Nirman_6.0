"""Camera-specific ROI masking and reference calibration loader."""

from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np

from config.settings import load_camera_configs


@dataclass
class CameraCalibration:
    """Per-camera ROI polygon and calibrated maximum water pixel count."""

    camera_id: str
    name: str
    location: str
    default_analysis_mode: str
    calibrated_max_water_pixels: int
    roi_polygon_normalized: List[Tuple[float, float]]
    exclude_top_banner_ratio: float


def get_camera_calibration(camera_id: str) -> CameraCalibration:
    """Load camera calibration from camera_config.yaml, falling back to 'default'."""
    cfg = load_camera_configs()
    cameras = cfg.get("cameras", {})
    raw = cameras.get(camera_id) or cameras.get("default")
    if not raw:
        raise KeyError(f"Camera '{camera_id}' and fallback 'default' missing from camera_config.yaml")

    poly = [(float(pt[0]), float(pt[1])) for pt in raw.get("roi_polygon_normalized", [])]
    return CameraCalibration(
        camera_id=camera_id,
        name=str(raw.get("name", camera_id)),
        location=str(raw.get("location", "Unknown")),
        default_analysis_mode=str(raw.get("default_analysis_mode", "roi_based")),
        calibrated_max_water_pixels=int(raw.get("calibrated_max_water_pixels", 160000)),
        roi_polygon_normalized=poly,
        exclude_top_banner_ratio=float(raw.get("exclude_top_banner_ratio", 0.10)),
    )


def build_roi_mask(height: int, width: int, calibration: CameraCalibration) -> np.ndarray:
    """Build a binary [H, W] uint8 ROI mask (1=valid river region, 0=excluded)."""
    mask = np.zeros((height, width), dtype=np.uint8)
    if calibration.roi_polygon_normalized:
        pts = np.array(
            [
                [int(round(x * width)), int(round(y * height))]
                for x, y in calibration.roi_polygon_normalized
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(mask, [pts], 1)
    else:
        mask[:, :] = 1

    # Exclude top camera timestamp/OSD banner region
    banner_rows = int(round(height * calibration.exclude_top_banner_ratio))
    if banner_rows > 0:
        mask[:banner_rows, :] = 0
    return mask
