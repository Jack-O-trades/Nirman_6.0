"""DINOv2 feature extraction backbone with Multi-Scale ViT-to-FPN adapter.

Selected Variant: facebook/dinov2-small (ViT-S/14, ~22M params, 384-dim).
Chosen specifically for NVIDIA GTX 1650 (4 GB VRAM) compatibility while
preserving dense spatial patch tokens for water segmentation.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from transformers import AutoImageProcessor, Dinov2Model


class DINOv2MultiScaleFPN(nn.Module):
    """Project plain ViT patch tokens into 4-scale pyramid feature maps."""

    def __init__(self, embed_dim: int = 384, out_channels: int = 256) -> None:
        super().__init__()
        self.proj_s4 = nn.Sequential(
            nn.ConvTranspose2d(embed_dim, out_channels, kernel_size=2, stride=2),
            nn.GroupNorm(16, out_channels),
            nn.GELU(),
            nn.ConvTranspose2d(out_channels, out_channels, kernel_size=2, stride=2),
        )
        self.proj_s8 = nn.Sequential(
            nn.ConvTranspose2d(embed_dim, out_channels, kernel_size=2, stride=2),
            nn.GroupNorm(16, out_channels),
            nn.GELU(),
        )
        self.proj_s16 = nn.Conv2d(embed_dim, out_channels, kernel_size=1)
        self.proj_s32 = nn.Conv2d(embed_dim, out_channels, kernel_size=3, stride=2, padding=1)

    def forward(self, spatial_tokens: List[torch.Tensor]) -> Dict[str, torch.Tensor]:
        """Convert 4 intermediate spatial token grids into {p2, p3, p4, p5}."""
        f4, f8, f16, f32 = spatial_tokens
        return {
            "p2": self.proj_s4(f4),
            "p3": self.proj_s8(f8),
            "p4": self.proj_s16(f16),
            "p5": self.proj_s32(f32),
        }


class DINOv2Encoder(nn.Module):
    """Wrapper around Hugging Face Dinov2Model with patch-token extraction."""

    def __init__(
        self,
        model_name: str = "facebook/dinov2-small",
        cache_dir: Optional[Path] = None,
        freeze_backbone: bool = True,
        fpn_channels: int = 256,
    ) -> None:
        super().__init__()
        self.model_name = model_name
        cache_str = str(cache_dir) if cache_dir else None

        self.processor = AutoImageProcessor.from_pretrained(model_name, cache_dir=cache_str)
        self.backbone = Dinov2Model.from_pretrained(model_name, cache_dir=cache_str)
        self.embed_dim = int(self.backbone.config.hidden_size)
        self.patch_size = int(self.backbone.config.patch_size)
        self.fpn_adapter = DINOv2MultiScaleFPN(self.embed_dim, fpn_channels)

        if freeze_backbone:
            self.freeze()

    def freeze(self) -> None:
        """Freeze DINOv2 backbone weights for low-VRAM transfer learning."""
        for param in self.backbone.parameters():
            param.requires_grad = False

    def unfreeze_last_blocks(self, n_blocks: int = 2) -> None:
        """Selectively unfreeze the last N transformer blocks for fine-tuning."""
        self.freeze()
        layers = self.backbone.encoder.layer
        for block in layers[-n_blocks:]:
            for param in block.parameters():
                param.requires_grad = True

    def preprocess_pil(self, images: List[Image.Image], target_size: int = 518) -> torch.Tensor:
        """Normalize PIL images using DINOv2 ImageNet mean/std statistics."""
        inputs = self.processor(
            images=images,
            size={"height": target_size, "width": target_size},
            do_center_crop=False,
            return_tensors="pt",
        )
        return inputs["pixel_values"]

    @staticmethod
    def _tokens_to_grid(tokens: torch.Tensor, h_patches: int, w_patches: int) -> torch.Tensor:
        """Drop CLS token and reshape [B, 1 + H*W, C] -> [B, C, H, W]."""
        patch_tokens = tokens[:, 1:, :]
        b, _, c = patch_tokens.shape
        return patch_tokens.transpose(1, 2).reshape(b, c, h_patches, w_patches)

    def extract_patch_tokens(self, pixel_values: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor]]:
        """Return final patch grid and 4 intermediate spatial grids for FPN."""
        _, _, h_img, w_img = pixel_values.shape
        h_p = h_img // self.patch_size
        w_p = w_img // self.patch_size

        outputs = self.backbone(pixel_values=pixel_values, output_hidden_states=True)
        hidden = outputs.hidden_states
        total_layers = len(hidden) - 1
        tap_indices = [
            max(1, total_layers // 4),
            max(2, total_layers // 2),
            max(3, (3 * total_layers) // 4),
            total_layers,
        ]
        grids = [self._tokens_to_grid(hidden[idx], h_p, w_p) for idx in tap_indices]
        return grids[-1], grids

    def forward(self, pixel_values: torch.Tensor) -> Dict[str, torch.Tensor]:
        """Extract multi-scale FPN feature maps compatible with segmentation decoders."""
        _, grids = self.extract_patch_tokens(pixel_values)
        return self.fpn_adapter(grids)
