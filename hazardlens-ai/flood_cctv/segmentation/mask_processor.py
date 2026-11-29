"""Binary water mask post-processing, connected-component filtering, and overlays."""

import cv2
import numpy as np


def clean_binary_water_mask(
    raw_mask: np.ndarray,
    roi_mask: np.ndarray,
    min_component_pixels: int = 120,
) -> np.ndarray:
    """Apply ROI mask, filter small noise components, and return binary 0/1 uint8 mask."""
    if raw_mask.shape[:2] != roi_mask.shape[:2]:
        raise ValueError(
            f"Mask shape {raw_mask.shape[:2]} does not match ROI shape {roi_mask.shape[:2]}"
        )

    masked = ((raw_mask > 0) & (roi_mask > 0)).astype(np.uint8)
    if min_component_pixels <= 1:
        return masked

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(masked, connectivity=8)
    cleaned = np.zeros_like(masked, dtype=np.uint8)
    for label_id in range(1, num_labels):
        area = int(stats[label_id, cv2.CC_STAT_AREA])
        if area >= min_component_pixels:
            cleaned[labels == label_id] = 1
    return cleaned


def create_segmentation_overlay(
    image_rgb: np.ndarray,
    binary_mask: np.ndarray,
    roi_mask: np.ndarray,
    alpha: float = 0.42,
) -> np.ndarray:
    """Render cyan/blue water overlay and subtle ROI boundary on the RGB frame."""
    overlay = image_rgb.copy()
    water_color = np.array([30, 144, 255], dtype=np.uint8)

    water_idx = binary_mask > 0
    if np.any(water_idx):
        blended = (
            (1.0 - alpha) * overlay[water_idx].astype(np.float32)
            + alpha * water_color.astype(np.float32)
        ).astype(np.uint8)
        overlay[water_idx] = blended

    # Draw ROI contour in amber so excluded zones are visually transparent
    contours, _ = cv2.findContours(roi_mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(overlay, contours, -1, (245, 158, 11), 2)
    return overlay
