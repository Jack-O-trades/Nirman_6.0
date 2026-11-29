"""Pydantic schemas for the River CCTV Flood Hazard Assessment API."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class StreamAnalyzeRequest(BaseModel):
    camera_id: str = Field(..., min_length=1, max_length=64)
    rtsp_url: str = Field(..., min_length=7, max_length=512)
    analysis_mode: Optional[Literal["roi_based", "reference_normalized"]] = None
    sample_frames: int = Field(default=5, ge=1, le=30)


class VisualizationPayload(BaseModel):
    original_frame: str
    water_mask: str
    overlay: str
    trend_chart: str


class VideoAnalysisResponse(BaseModel):
    analysis_id: str
    camera_id: str
    timestamp: str
    analysis_mode: Literal["roi_based", "reference_normalized"]
    hazard_level: Literal["NORMAL", "ATTENTION", "CAUTION", "WARNING", "ALERT"]
    water_area_ratio: float
    previous_water_area_ratio: float
    rolling_average_ratio: float
    rate_of_change_per_sec: float
    water_pixel_count: int
    non_water_pixel_count: int
    valid_roi_pixel_count: int
    calibrated_max_water_pixels: int
    trend: Literal["INCREASING", "DECREASING", "STABLE"]
    elevated_duration_seconds: float
    hazard_transitions: List[Dict[str, Any]]
    frames_processed: int
    processing_fps: float
    confidence: Optional[float] = None
    processing_time_seconds: float
    model_info: Dict[str, Any]
    timeline: List[Dict[str, Any]]
    visualization: VisualizationPayload
    warning: str
