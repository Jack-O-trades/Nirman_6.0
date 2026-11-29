"""Image preprocessing helpers for CCTV frames."""

from typing import Tuple

import cv2
import numpy as np


def resize_for_model(image_rgb: np.ndarray, max_dim: int = 512) -> Tuple[np.ndarray, Tuple[int, int]]:
    """Resize an RGB frame while preserving aspect ratio; returns (resized, original_hw)."""
    h, w = image_rgb.shape[:2]
    if max(h, w) <= max_dim:
        return image_rgb, (h, w)
    scale = max_dim / float(max(h, w))
    new_w = max(14, int(round(w * scale)))
    new_h = max(14, int(round(h * scale)))
    resized = cv2.resize(image_rgb, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return resized, (h, w)
