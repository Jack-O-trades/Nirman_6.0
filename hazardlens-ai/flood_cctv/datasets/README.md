# Flood CCTV Datasets

Store raw CCTV videos in `datasets/raw/` and extracted frames + binary water masks (0=non-water, 1=water) in `datasets/processed/` with a `manifest.json` file.
Both directories are excluded from Git. Splits are grouped by `video_id`/`camera_id` to prevent temporal frame leakage.
