"""Configuration loader for River CCTV Flood Hazard Assessment."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class FloodCCTVSettings(BaseSettings):
    """Application settings loaded from environment variables or defaults."""

    model_config = SettingsConfigDict(
        env_prefix="FLOOD_CCTV_",
        env_file=str(BASE_DIR / ".env"),
        extra="ignore",
    )

    host: str = "0.0.0.0"
    port: int = 8001
    cors_origins: str = "http://localhost:5173,http://localhost:3001"
    log_level: str = "INFO"

    # Model settings (GTX 1650 4GB VRAM defaults)
    dinov2_model: str = "facebook/dinov2-small"
    mask2former_model: str = "facebook/mask2former-swin-tiny-ade-semantic"
    use_fp16: bool = True
    inference_size: int = 512
    frame_interval_sec: float = 1.0
    max_upload_mb: int = 150
    max_frames: int = 60

    # Local directories
    checkpoints_dir: Path = BASE_DIR / "checkpoints"
    datasets_dir: Path = BASE_DIR / "datasets"
    outputs_dir: Path = BASE_DIR / "outputs"
    risk_thresholds_path: Path = BASE_DIR / "config" / "risk_thresholds.yaml"
    camera_config_path: Path = BASE_DIR / "config" / "camera_config.yaml"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> FloodCCTVSettings:
    """Return cached FloodCCTVSettings instance."""
    settings = FloodCCTVSettings()
    for sub in ("frames", "masks", "visualizations", "reports"):
        (settings.outputs_dir / sub).mkdir(parents=True, exist_ok=True)
    settings.checkpoints_dir.mkdir(parents=True, exist_ok=True)
    return settings


def load_yaml_config(path: Path) -> Dict[str, Any]:
    """Safely load a YAML configuration file."""
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_risk_thresholds() -> Dict[str, Any]:
    """Load experimental flood hazard thresholds from YAML."""
    return load_yaml_config(get_settings().risk_thresholds_path)


def load_camera_configs() -> Dict[str, Any]:
    """Load camera-specific ROI and calibration profiles from YAML."""
    return load_yaml_config(get_settings().camera_config_path)
