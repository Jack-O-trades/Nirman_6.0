"""Standalone FastAPI application for River CCTV Flood Hazard Assessment."""

import sys
from pathlib import Path

# Ensure flood_cctv root is on sys.path when executed directly
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as flood_cctv_router
from config.settings import get_settings
from utils.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(
    title="HazardLens River CCTV Flood Hazard Assessment API",
    version="1.0.0",
    description=(
        "Independent DINOv2 + Mask2Former-based River CCTV water segmentation, "
        "ratio calculation, and temporal flood hazard assessment service."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(flood_cctv_router)
