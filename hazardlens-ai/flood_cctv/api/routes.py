"""FastAPI routes for River CCTV Flood Hazard Assessment."""

import json
import re
import tempfile
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from api.schemas import StreamAnalyzeRequest, VideoAnalysisResponse
from config.settings import get_settings, load_camera_configs
from inference.video_inference import run_video_flood_analysis
from models.gpu_manager import get_gpu_diagnostics
from preprocessing.camera_calibration import get_camera_calibration
from preprocessing.frame_extractor import connect_rtsp_stream

router = APIRouter(prefix="/flood-cctv", tags=["Flood CCTV Hazard Assessment"])

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv"}
SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


@router.get("/health")
def health_check():
    """Return service health and live CUDA/VRAM diagnostics."""
    diag = get_gpu_diagnostics()
    return {
        "status": "ok",
        "service": "flood_cctv",
        "gpu": diag.to_dict(),
    }


@router.get("/models")
def list_models():
    """Describe active DINOv2 & Mask2Former model configuration and local checkpoints."""
    settings = get_settings()
    local_ckpts = sorted(p.name for p in settings.checkpoints_dir.glob("*.pt"))
    return {
        "dinov2_backbone": settings.dinov2_model,
        "mask2former_pretrained": settings.mask2former_model,
        "use_fp16": settings.use_fp16,
        "inference_size": settings.inference_size,
        "local_checkpoints": local_ckpts,
        "architectural_note": (
            "DINOv2 (ViT-S/14) uses a Multi-Scale ViT-to-FPN adapter for custom fine-tuning, "
            "while pretrained Mask2Former (Swin-Tiny ADE20K) provides out-of-the-box water masks."
        ),
    }


@router.get("/cameras/{camera_id}/configuration")
def get_camera_config(camera_id: str):
    """Return ROI polygon, calibration max water pixels, and default mode for a camera."""
    if not SAFE_ID_PATTERN.match(camera_id):
        raise HTTPException(status_code=400, detail="Invalid camera_id format.")
    cal = get_camera_calibration(camera_id)
    all_cams = list((load_camera_configs().get("cameras") or {}).keys())
    return {
        "camera_id": cal.camera_id,
        "name": cal.name,
        "location": cal.location,
        "default_analysis_mode": cal.default_analysis_mode,
        "calibrated_max_water_pixels": cal.calibrated_max_water_pixels,
        "roi_polygon_normalized": cal.roi_polygon_normalized,
        "exclude_top_banner_ratio": cal.exclude_top_banner_ratio,
        "available_cameras": all_cams,
    }


@router.get("/results/{analysis_id}")
def get_analysis_result(analysis_id: str):
    """Fetch a previously saved JSON analysis report by ID."""
    if not SAFE_ID_PATTERN.match(analysis_id):
        raise HTTPException(status_code=400, detail="Invalid analysis_id format.")
    settings = get_settings()
    report_path = (settings.outputs_dir / "reports" / f"{analysis_id}.json").resolve()
    reports_root = (settings.outputs_dir / "reports").resolve()
    if reports_root not in report_path.parents or not report_path.exists():
        raise HTTPException(status_code=404, detail="Analysis report not found.")
    return json.loads(report_path.read_text(encoding="utf-8"))


@router.post("/analyze/video", response_model=VideoAnalysisResponse)
async def analyze_cctv_video(
    video: UploadFile = File(..., description="CCTV video file (.mp4, .avi, .mov, .mkv)"),
    camera_id: str = Form(default="camera_001"),
    analysis_mode: Optional[Literal["roi_based", "reference_normalized"]] = Form(default=None),
    interval_seconds: Optional[float] = Form(default=None),
):
    """Accept CCTV video only, sample frames internally, and return flood hazard assessment."""
    if not SAFE_ID_PATTERN.match(camera_id):
        raise HTTPException(status_code=400, detail="Invalid camera_id format.")

    suffix = Path(video.filename or "").suffix.lower()
    if suffix not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Only CCTV video uploads are accepted ({', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}).",
        )

    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    raw_bytes = await video.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video file is empty.")
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Video exceeds maximum allowed size of {settings.max_upload_mb} MB.",
        )

    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)

        result = run_video_flood_analysis(
            video_path=tmp_path,
            camera_id=camera_id,
            analysis_mode=analysis_mode,
            interval_seconds=interval_seconds,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@router.post("/analyze/stream")
def analyze_rtsp_stream(payload: StreamAnalyzeRequest):
    """RTSP stream analysis endpoint (requires valid live RTSP credentials/network)."""
    try:
        cap = connect_rtsp_stream(payload.rtsp_url)
        cap.release()
        return {
            "status": "connected",
            "camera_id": payload.camera_id,
            "message": "RTSP handshake succeeded. Live stream frame sampling is ready.",
        }
    except (ValueError, ConnectionError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
