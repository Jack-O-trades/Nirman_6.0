"""End-to-end single-frame water segmentation pipeline."""

from dataclasses import dataclass
from typing import Any, Dict, Optional

import numpy as np
import torch
from PIL import Image

from models.mask2former_segmenter import DINOv2WaterSegmenter, PretrainedMask2FormerSegmenter
from models.model_loader import get_model_registry
from preprocessing.camera_calibration import CameraCalibration, build_roi_mask, get_camera_calibration
from segmentation.mask_processor import clean_binary_water_mask, create_segmentation_overlay
from segmentation.water_area_calculator import AnalysisMode, WaterAreaMetrics, calculate_water_area_metrics


@dataclass
class FrameSegmentationResult:
    """Outputs for a single processed CCTV frame."""

    original_rgb: np.ndarray
    binary_water_mask: np.ndarray
    roi_mask: np.ndarray
    overlay_rgb: np.ndarray
    metrics: WaterAreaMetrics
    model_meta: Dict[str, Any]


def segment_water_frame(
    image_rgb: np.ndarray,
    camera_id: str = "camera_001",
    analysis_mode: Optional[AnalysisMode] = None,
    min_component_pixels: int = 120,
    prefer_gpu: bool = True,
) -> FrameSegmentationResult:
    """Segment water in an RGB CCTV frame and compute ROI/reference-normalized metrics."""
    calibration: CameraCalibration = get_camera_calibration(camera_id)
    mode: AnalysisMode = analysis_mode or calibration.default_analysis_mode  # type: ignore[assignment]

    h, w = image_rgb.shape[:2]
    roi_mask = build_roi_mask(h, w, calibration)

    registry = get_model_registry()
    segmenter = registry.get_segmenter(prefer_gpu=prefer_gpu)

    if isinstance(segmenter, PretrainedMask2FormerSegmenter):
        raw_mask, model_meta = segmenter.predict_water_mask(image_rgb)
    elif isinstance(segmenter, DINOv2WaterSegmenter):
        device = next(segmenter.parameters()).device
        pil_img = Image.fromarray(image_rgb)
        pixel_values = segmenter.encoder.preprocess_pil([pil_img], target_size=518).to(device)
        with torch.inference_mode():
            logits = segmenter(pixel_values)
            pred = torch.argmax(logits, dim=1)[0].cpu().numpy().astype(np.uint8)
        raw_mask = np.array(Image.fromarray(pred).resize((w, h), resample=Image.NEAREST))
        model_meta = {"backend": "dinov2_fpn_water_segmenter", "model_name": segmenter.encoder.model_name}
    else:
        raise TypeError(f"Unsupported segmenter instance: {type(segmenter)}")

    binary_mask = clean_binary_water_mask(raw_mask, roi_mask, min_component_pixels=min_component_pixels)
    overlay_rgb = create_segmentation_overlay(image_rgb, binary_mask, roi_mask)
    metrics = calculate_water_area_metrics(
        binary_water_mask=binary_mask,
        roi_mask=roi_mask,
        analysis_mode=mode,
        calibrated_max_water_pixels=calibration.calibrated_max_water_pixels,
    )

    return FrameSegmentationResult(
        original_rgb=image_rgb,
        binary_water_mask=binary_mask,
        roi_mask=roi_mask,
        overlay_rgb=overlay_rgb,
        metrics=metrics,
        model_meta=model_meta,
    )
