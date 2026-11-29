"""Unified model loader with local checkpoint caching & GTX 1650 memory safety."""

from pathlib import Path
from typing import Any, Optional

import torch

from config.settings import get_settings
from models.gpu_manager import clear_cuda_cache, get_inference_device
from models.mask2former_segmenter import DINOv2WaterSegmenter, PretrainedMask2FormerSegmenter


class FloodModelRegistry:
    """Loads one active segmentation model at a time to respect 4GB VRAM."""

    def __init__(self) -> None:
        self._active_segmenter: Optional[Any] = None
        self._active_mode: Optional[str] = None

    def get_segmenter(
        self,
        checkpoint_path: Optional[Path] = None,
        prefer_gpu: bool = True,
    ) -> Any:
        """Load custom DINOv2+FPN checkpoint if provided, else pretrained Mask2Former."""
        settings = get_settings()
        device = get_inference_device(prefer_gpu=prefer_gpu)

        if checkpoint_path is not None:
            if not checkpoint_path.exists():
                raise FileNotFoundError(
                    f"Requested flood CCTV checkpoint not found: {checkpoint_path}. "
                    "Verify the checkpoint path or run training first."
                )
            if self._active_mode == f"ckpt:{checkpoint_path}" and self._active_segmenter is not None:
                return self._active_segmenter

            self.unload()
            model = DINOv2WaterSegmenter(
                dinov2_model=settings.dinov2_model,
                cache_dir=settings.checkpoints_dir,
                freeze_backbone=True,
            )
            state = torch.load(checkpoint_path, map_location=device, weights_only=True)
            model.load_state_dict(state["model_state_dict"] if "model_state_dict" in state else state)
            model.to(device)
            model.eval()
            self._active_segmenter = model
            self._active_mode = f"ckpt:{checkpoint_path}"
            return model

        if self._active_mode == "pretrained_mask2former" and self._active_segmenter is not None:
            return self._active_segmenter

        self.unload()
        segmenter = PretrainedMask2FormerSegmenter(
            model_name=settings.mask2former_model,
            device=device,
            use_fp16=settings.use_fp16,
            cache_dir=settings.checkpoints_dir,
        )
        self._active_segmenter = segmenter
        self._active_mode = "pretrained_mask2former"
        return segmenter

    def unload(self) -> None:
        """Release active model from GPU memory."""
        self._active_segmenter = None
        self._active_mode = None
        clear_cuda_cache()


_REGISTRY = FloodModelRegistry()


def get_model_registry() -> FloodModelRegistry:
    return _REGISTRY
