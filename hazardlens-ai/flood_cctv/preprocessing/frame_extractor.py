"""Video frame extraction for MP4 CCTV footage and future RTSP streams."""

from dataclasses import dataclass
from pathlib import Path
from typing import List

import cv2
import numpy as np


@dataclass
class ExtractedFrame:
    """Internal video frame extracted for segmentation."""

    frame_index: int
    timestamp_seconds: float
    image_rgb: np.ndarray


def extract_frames_from_video(
    video_path: Path,
    interval_seconds: float = 1.0,
    max_frames: int = 60,
) -> List[ExtractedFrame]:
    """Sample frames from a local MP4/AVI/MOV video at configurable intervals."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if interval_seconds <= 0:
        raise ValueError("interval_seconds must be greater than 0")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError(f"Unable to open video file: {video_path}")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not fps or fps <= 0:
            fps = 25.0
        frame_step = max(1, int(round(fps * interval_seconds)))

        frames: List[ExtractedFrame] = []
        idx = 0
        while len(frames) < max_frames:
            ok, frame_bgr = cap.read()
            if not ok:
                break
            if idx % frame_step == 0:
                frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                frames.append(
                    ExtractedFrame(
                        frame_index=idx,
                        timestamp_seconds=round(idx / fps, 3),
                        image_rgb=frame_rgb,
                    )
                )
            idx += 1

        if not frames:
            raise ValueError("No readable video frames could be extracted from the uploaded file.")
        return frames
    finally:
        cap.release()


def connect_rtsp_stream(rtsp_url: str) -> cv2.VideoCapture:
    """Placeholder connector for future authenticated live RTSP CCTV streams.

    Requires valid network access and camera credentials; not enabled without them.
    """
    if not rtsp_url or not rtsp_url.lower().startswith("rtsp://"):
        raise ValueError("Invalid RTSP URL. Expected an 'rtsp://' stream URI.")
    cap = cv2.VideoCapture(rtsp_url)
    if not cap.isOpened():
        raise ConnectionError(
            "Unable to open RTSP stream. Verify camera credentials, VPN/network access, and stream URI."
        )
    return cap
