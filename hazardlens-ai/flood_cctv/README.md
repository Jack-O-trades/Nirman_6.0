# River CCTV Flood Hazard Assessment System (`flood_cctv`)

Independent DINOv2 + Mask2Former-based video water-segmentation, ratio calculation, and temporal flood hazard assessment service for **HazardLens**.

## 1. Architecture Overview
- **Completely isolated** from existing `hazardlens-ai/app.py` (YOLOv8 image detection & route scoring).
- Runs standalone FastAPI on port `8001`, proxied by Node.js Express at `/api/flood-cctv/*`, and consumed by the React **River CCTV Monitor** page (`/dashboard/flood-cctv`).

## 2. Quick Start (Windows PowerShell)

### Create Isolated Virtual Environment & Install CUDA PyTorch (GTX 1650)
```powershell
cd hazardlens-ai\flood_cctv
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements.txt
```

### Run GPU Diagnostics
```powershell
python utils\gpu_diagnostics.py
```

### Start FastAPI Service
```powershell
python -m uvicorn app:app --reload --port 8001
```

### Run Unit Tests
```powershell
python -m pytest tests -v
```

## 3. Known Limitations
- Pretrained `facebook/mask2former-swin-tiny-ade-semantic` is trained on ADE20K general scenes (`water`, `river`, `sea`, `lake`); turbid/muddy floodwater under night/rain glare requires fine-tuning on labeled river CCTV frames.
- Experimental hazard thresholds (`<14%` Normal, `14–21%` Attention, `21–28%` Caution, `28–35%` Warning, `>=35%` Alert) are research baselines and **not** official government flood warnings.
- Quantitative IoU/Dice evaluation requires ground-truth segmentation masks in `datasets/processed/`.
