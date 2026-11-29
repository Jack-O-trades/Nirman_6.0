"""Dataset loader with camera/video-grouped splitting to prevent frame leakage."""

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
from PIL import Image
from torch.utils.data import Dataset


class FloodSegmentationDataset(Dataset):
    """Loads CCTV frames and binary water masks (0=non-water, 1=water)."""

    def __init__(
        self,
        samples: List[Tuple[Path, Path]],
        processor,
        image_size: int = 518,
    ) -> None:
        self.samples = samples
        self.processor = processor
        self.image_size = image_size

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        img_path, mask_path = self.samples[idx]
        image = Image.open(img_path).convert("RGB")
        mask = Image.open(mask_path).convert("L").resize(
            (self.image_size, self.image_size), resample=Image.NEAREST
        )

        pixel_values = self.processor(
            images=image,
            size={"height": self.image_size, "width": self.image_size},
            do_center_crop=False,
            return_tensors="pt",
        )["pixel_values"].squeeze(0)

        mask_np = (np.array(mask) > 127).astype(np.int64)
        return {
            "pixel_values": pixel_values,
            "labels": torch.from_numpy(mask_np),
        }


def build_camera_grouped_splits(
    manifest_path: Path,
    val_ratio: float = 0.2,
    test_ratio: float = 0.1,
) -> Dict[str, List[Tuple[Path, Path]]]:
    """Split samples by camera_id/video_id (never randomly by frame) to avoid leakage.

    Expected manifest JSON format:
    [{"image_path": "...", "mask_path": "...", "camera_id": "...", "video_id": "..."}]
    """
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Dataset manifest not found: {manifest_path}. "
            "Provide ground-truth segmentation annotations before running training."
        )

    records = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not records:
        raise ValueError("Dataset manifest is empty.")

    groups: Dict[str, List[Tuple[Path, Path]]] = {}
    base_dir = manifest_path.parent
    for rec in records:
        group_key = str(rec.get("video_id") or rec.get("camera_id") or "default")
        img_p = (base_dir / rec["image_path"]).resolve()
        msk_p = (base_dir / rec["mask_path"]).resolve()
        groups.setdefault(group_key, []).append((img_p, msk_p))

    group_keys = sorted(groups.keys())
    n = len(group_keys)
    if n < 3:
        return {"train": [s for k in group_keys for s in groups[k]], "val": [], "test": []}

    n_test = max(1, int(round(n * test_ratio)))
    n_val = max(1, int(round(n * val_ratio)))
    n_train = max(1, n - n_val - n_test)

    train_keys = group_keys[:n_train]
    val_keys = group_keys[n_train : n_train + n_val]
    test_keys = group_keys[n_train + n_val :]

    return {
        "train": [s for k in train_keys for s in groups[k]],
        "val": [s for k in val_keys for s in groups[k]],
        "test": [s for k in test_keys for s in groups[k]],
    }
