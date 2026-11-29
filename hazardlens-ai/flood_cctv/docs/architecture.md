# System Architecture

```text
React (/dashboard/flood-cctv)
   │  MP4/AVI/MOV/MKV Upload (Video Only)
   ▼
Express Proxy (/api/flood-cctv/*)
   │
   ▼
FastAPI (flood_cctv/app.py :8001)
   ├─► Frame Extractor (OpenCV interval sampling)
   ├─► Camera Calibration (YAML ROI polygon + max water baseline)
   ├─► Water Segmentation (DINOv2 ViT-S/14 + FPN / Mask2Former Swin-Tiny)
   ├─► Mask Processor (8-connected component noise removal + overlay)
   ├─► Water Area Calculator (roi_based & reference_normalized)
   ├─► Risk Classifier (YAML 5-tier thresholds)
   └─► Temporal Analyzer (rolling smoothing + trend detection + chart)
```
