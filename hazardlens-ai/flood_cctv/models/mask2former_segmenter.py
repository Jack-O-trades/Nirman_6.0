"""Mask2Former semantic segmentation & DINOv2-FPN water decoder.

Architectural Note:
1. `pretrained_mask2former` uses Hugging Face `facebook/mask2former-swin-tiny-ade-semantic`
   for immediate out-of-the-box semantic segmentation of ADE20K water classes
   (water, river, sea, lake, waterfall, pool).
2. `dinov2_mask_decoder` pairs `DINOv2Encoder` (ViT-S/14 + Multi-Scale FPN)
   with a multi-scale pixel/mask head (`Mask2FormerWaterHead`) for custom
   GPU fine-tuning on river CCTV datasets.
"""

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from transformers import Mask2FormerForUniversalSegmentation, Mask2FormerImageProcessor

from models.dinov2_encoder import DINOv2Encoder
from models.gpu_manager import clear_cuda_cache

# ADE20K semantic class IDs corresponding to water bodies
ADE20K_WATER_LABELS = {"water", "river", "sea", "lake", "waterfall", "swimming pool"}


class Mask2FormerWaterHead(nn.Module):
    """Lightweight multi-scale pixel decoder head over DINOv2-FPN features."""

    def __init__(self, in_channels: int = 256, num_classes: int = 2) -> None:
        super().__init__()
        self.lateral_p5 = nn.Conv2d(in_channels, 128, kernel_size=1)
        self.lateral_p4 = nn.Conv2d(in_channels, 128, kernel_size=1)
        self.lateral_p3 = nn.Conv2d(in_channels, 128, kernel_size=1)
        self.lateral_p2 = nn.Conv2d(in_channels, 128, kernel_size=1)

        self.refine = nn.Sequential(
            nn.Conv2d(128, 128, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(128),
            nn.GELU(),
            nn.Dropout2d(0.1),
            nn.Conv2d(128, num_classes, kernel_size=1),
        )

    def forward(self, fpn_features: Dict[str, torch.Tensor], target_hw: Tuple[int, int]) -> torch.Tensor:
        p5 = self.lateral_p5(fpn_features["p5"])
        p4 = self.lateral_p4(fpn_features["p4"]) + F.interpolate(p5, size=fpn_features["p4"].shape[-2:], mode="bilinear", align_corners=False)
        p3 = self.lateral_p3(fpn_features["p3"]) + F.interpolate(p4, size=fpn_features["p3"].shape[-2:], mode="bilinear", align_corners=False)
        p2 = self.lateral_p2(fpn_features["p2"]) + F.interpolate(p3, size=fpn_features["p2"].shape[-2:], mode="bilinear", align_corners=False)
        logits = self.refine(p2)
        return F.interpolate(logits, size=target_hw, mode="bilinear", align_corners=False)


class DINOv2WaterSegmenter(nn.Module):
    """Trainable DINOv2 (ViT-S/14) + Multi-Scale FPN + Water Decoder."""

    def __init__(
        self,
        dinov2_model: str = "facebook/dinov2-small",
        cache_dir: Optional[Path] = None,
        freeze_backbone: bool = True,
    ) -> None:
        super().__init__()
        self.encoder = DINOv2Encoder(
            model_name=dinov2_model,
            cache_dir=cache_dir,
            freeze_backbone=freeze_backbone,
        )
        self.head = Mask2FormerWaterHead(in_channels=256, num_classes=2)

    def forward(self, pixel_values: torch.Tensor) -> torch.Tensor:
        fpn_feats = self.encoder(pixel_values)
        return self.head(fpn_feats, pixel_values.shape[-2:])


class PretrainedMask2FormerSegmenter:
    """Inference wrapper around Hugging Face Mask2Former semantic segmentation."""

    def __init__(
        self,
        model_name: str = "facebook/mask2former-swin-tiny-ade-semantic",
        device: Optional[torch.device] = None,
        use_fp16: bool = True,
        cache_dir: Optional[Path] = None,
    ) -> None:
        self.model_name = model_name
        self.device = device or torch.device("cpu")
        self.use_fp16 = use_fp16 and self.device.type == "cuda"
        cache_str = str(cache_dir) if cache_dir else None

        self.processor = Mask2FormerImageProcessor.from_pretrained(model_name, cache_dir=cache_str)
        self.model = Mask2FormerForUniversalSegmentation.from_pretrained(model_name, cache_dir=cache_str)
        self.model.to(self.device)
        self.model.eval()

        id2label = getattr(self.model.config, "id2label", {}) or {}
        self.water_class_ids = {
            int(idx)
            for idx, lbl in id2label.items()
            if str(lbl).lower() in ADE20K_WATER_LABELS
        }

    @torch.inference_mode()
    def predict_water_mask(self, image_rgb: np.ndarray) -> Tuple[np.ndarray, Dict[str, Any]]:
        """Run semantic segmentation on an RGB frame and return binary mask [H, W]."""
        h, w = image_rgb.shape[:2]
        pil_img = Image.fromarray(image_rgb)
        inputs = self.processor(images=pil_img, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        try:
            if self.use_fp16:
                with torch.amp.autocast("cuda", dtype=torch.float16):
                    outputs = self.model(**inputs)
            else:
                outputs = self.model(**inputs)
        except torch.cuda.OutOfMemoryError as exc:
            clear_cuda_cache()
            raise RuntimeError(
                "CUDA OutOfMemoryError during Mask2Former inference on GTX 1650. "
                "Reduce inference_size or close other GPU applications."
            ) from exc

        seg_map = self.processor.post_process_semantic_segmentation(
            outputs, target_sizes=[(h, w)]
        )[0].cpu().numpy()

        binary_mask = np.isin(seg_map, list(self.water_class_ids)).astype(np.uint8)
        detected_ids = set(np.unique(seg_map).tolist())
        matched_water_ids = sorted(detected_ids.intersection(self.water_class_ids))

        return binary_mask, {
            "backend": "pretrained_mask2former",
            "model_name": self.model_name,
            "matched_water_class_ids": matched_water_ids,
        }
