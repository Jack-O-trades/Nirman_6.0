"""CLI entrypoint for CUDA-based DINOv2 + Mask2Former-style water segmentation training."""

import argparse
from pathlib import Path

from torch.utils.data import DataLoader

from config.settings import get_settings
from models.gpu_manager import require_cuda_for_training
from models.mask2former_segmenter import DINOv2WaterSegmenter
from training.dataset_loader import FloodSegmentationDataset, build_camera_grouped_splits
from training.trainer import TrainConfig, train_water_segmenter


def main() -> None:
    parser = argparse.ArgumentParser(description="Train DINOv2+FPN Water Segmentation Head on CUDA")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to dataset manifest.json")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--resume", type=Path, default=None)
    args = parser.parse_args()

    require_cuda_for_training()
    settings = get_settings()
    splits = build_camera_grouped_splits(args.manifest)

    model = DINOv2WaterSegmenter(
        dinov2_model=settings.dinov2_model,
        cache_dir=settings.checkpoints_dir,
        freeze_backbone=True,
    )
    train_ds = FloodSegmentationDataset(splits["train"], model.encoder.processor, image_size=518)
    val_ds = FloodSegmentationDataset(splits["val"], model.encoder.processor, image_size=518)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, pin_memory=True)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, pin_memory=True) if len(val_ds) else None

    summary = train_water_segmenter(
        model=model,
        train_loader=train_loader,
        val_loader=val_loader,
        checkpoint_dir=settings.checkpoints_dir,
        cfg=TrainConfig(epochs=args.epochs, batch_size=args.batch_size, learning_rate=args.lr),
        resume_from=args.resume,
    )
    print("Training summary:", summary)


if __name__ == "__main__":
    main()
