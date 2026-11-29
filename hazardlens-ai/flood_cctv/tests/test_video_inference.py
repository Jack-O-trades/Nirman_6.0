"""Tests for MP4 video frame extraction and sampling intervals."""

import sys
from pathlib import Path
import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from preprocessing.frame_extractor import extract_frames_from_video


def test_extract_frames_from_synthetic_mp4(tmp_path: Path):
    video_file = tmp_path / "sample_river.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_file), fourcc, 10.0, (160, 120))
    assert writer.isOpened()
    for i in range(25):  # 2.5 seconds at 10 FPS
        frame = np.full((120, 160, 3), fill_value=i * 5, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    frames = extract_frames_from_video(video_file, interval_seconds=1.0, max_frames=10)
    assert len(frames) == 3  # frames 0, 10, 20
    assert frames[0].image_rgb.shape == (120, 160, 3)


def test_missing_video_raises():
    with pytest.raises(FileNotFoundError):
        extract_frames_from_video(Path("nonexistent_video.mp4"))
