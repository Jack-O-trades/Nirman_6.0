"""Sequential MP4 CCTV video flood hazard inference pipeline."""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import get_settings
from preprocessing.frame_extractor import extract_frames_from_video
from risk_assessment.risk_classifier import classify_flood_hazard
from risk_assessment.temporal_analyzer import analyze_temporal_series
from segmentation.water_area_calculator import AnalysisMode
from segmentation.water_segmentation import FrameSegmentationResult, segment_water_frame
from utils.visualization import (
    encode_binary_mask_to_data_url,
    encode_rgb_to_data_url,
    generate_trend_chart_data_url,
)


def run_video_flood_analysis(
    video_path: Path,
    camera_id: str = "camera_001",
    analysis_mode: Optional[AnalysisMode] = None,
    interval_seconds: Optional[float] = None,
    max_frames: Optional[int] = None,
    prefer_gpu: bool = True,
) -> Dict[str, Any]:
    """Extract sampled frames, segment water, classify hazard, and compute trend."""
    settings = get_settings()
    analysis_id = str(uuid.uuid4())
    t0 = time.perf_counter()

    sampled_frames = extract_frames_from_video(
        video_path=video_path,
        interval_seconds=interval_seconds or settings.frame_interval_sec,
        max_frames=max_frames or settings.max_frames,
    )

    frame_records: List[Dict[str, Any]] = []
    latest_seg: Optional[FrameSegmentationResult] = None

    for frame in sampled_frames:
        seg = segment_water_frame(
            image_rgb=frame.image_rgb,
            camera_id=camera_id,
            analysis_mode=analysis_mode,
            prefer_gpu=prefer_gpu,
        )
        cls = classify_flood_hazard(seg.metrics.water_area_ratio, camera_id=camera_id)
        latest_seg = seg
        frame_records.append(
            {
                "frame_index": frame.frame_index,
                "timestamp_seconds": frame.timestamp_seconds,
                "water_area_ratio": seg.metrics.water_area_ratio,
                "water_pixel_count": seg.metrics.water_pixel_count,
                "non_water_pixel_count": seg.metrics.non_water_pixel_count,
                "valid_roi_pixel_count": seg.metrics.valid_roi_pixel_count,
                "hazard_level": cls.hazard_level,
                "analysis_mode": seg.metrics.analysis_mode,
            }
        )

    assert latest_seg is not None
    temporal = analyze_temporal_series(frame_records)
    final_cls = classify_flood_hazard(temporal.current_water_area_ratio, camera_id=camera_id)

    chart_path = settings.outputs_dir / "visualizations" / f"{analysis_id}_trend.png"
    trend_chart_url = generate_trend_chart_data_url(temporal.timeline, output_path=chart_path)

    elapsed = round(time.perf_counter() - t0, 3)
    fps = round(len(sampled_frames) / elapsed, 2) if elapsed > 0 else 0.0

    result: Dict[str, Any] = {
        "analysis_id": analysis_id,
        "camera_id": camera_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "analysis_mode": latest_seg.metrics.analysis_mode,
        "hazard_level": final_cls.hazard_level,
        "water_area_ratio": temporal.current_water_area_ratio,
        "previous_water_area_ratio": temporal.previous_water_area_ratio,
        "rolling_average_ratio": temporal.rolling_average_ratio,
        "rate_of_change_per_sec": temporal.rate_of_change_per_sec,
        "water_pixel_count": latest_seg.metrics.water_pixel_count,
        "non_water_pixel_count": latest_seg.metrics.non_water_pixel_count,
        "valid_roi_pixel_count": latest_seg.metrics.valid_roi_pixel_count,
        "calibrated_max_water_pixels": latest_seg.metrics.calibrated_max_water_pixels,
        "trend": temporal.trend,
        "elevated_duration_seconds": temporal.elevated_duration_seconds,
        "hazard_transitions": temporal.hazard_transitions,
        "frames_processed": len(sampled_frames),
        "processing_fps": fps,
        "confidence": None,
        "processing_time_seconds": elapsed,
        "model_info": latest_seg.model_meta,
        "timeline": temporal.timeline,
        "visualization": {
            "original_frame": encode_rgb_to_data_url(latest_seg.original_rgb),
            "water_mask": encode_binary_mask_to_data_url(latest_seg.binary_water_mask),
            "overlay": encode_rgb_to_data_url(latest_seg.overlay_rgb),
            "trend_chart": trend_chart_url,
        },
        "warning": final_cls.warning,
    }

    report_file = settings.outputs_dir / "reports" / f"{analysis_id}.json"
    report_meta = {k: v for k, v in result.items() if k != "visualization"}
    report_file.write_text(json.dumps(report_meta, indent=2), encoding="utf-8")
    return result
