"""CUDA-enforced trainer optimized for NVIDIA GTX 1650 (4 GB VRAM)."""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torch.utils.tensorboard import SummaryWriter

from models.gpu_manager import clear_cuda_cache, get_gpu_diagnostics, require_cuda_for_training, reset_peak_memory
from training.checkpoint_manager import load_checkpoint, save_checkpoint
from training.evaluate import compute_segmentation_metrics


@dataclass
class TrainConfig:
    """Training hyperparameters tuned for GTX 1650 4 GB VRAM."""

    epochs: int = 20
    batch_size: int = 2
    grad_accum_steps: int = 4
    learning_rate: float = 3e-4
    weight_decay: float = 1e-4
    use_amp_fp16: bool = True
    early_stopping_patience: int = 5
    freeze_backbone: bool = True
    unfreeze_last_blocks: int = 0


def train_water_segmenter(
    model: nn.Module,
    train_loader: DataLoader,
    val_loader: Optional[DataLoader],
    checkpoint_dir: Path,
    cfg: TrainConfig,
    resume_from: Optional[Path] = None,
) -> Dict[str, float]:
    """Run CUDA-only transfer-learning training with FP16 AMP and early stopping."""
    device = require_cuda_for_training()
    reset_peak_memory()

    if hasattr(model, "encoder"):
        if cfg.freeze_backbone:
            model.encoder.freeze()
        if cfg.unfreeze_last_blocks > 0:
            model.encoder.unfreeze_last_blocks(cfg.unfreeze_last_blocks)

    model.to(device)
    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable_params, lr=cfg.learning_rate, weight_decay=cfg.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, cfg.epochs))
    criterion = nn.CrossEntropyLoss()
    scaler = torch.amp.GradScaler("cuda", enabled=cfg.use_amp_fp16)

    start_epoch = 0
    best_iou = 0.0
    no_improve = 0

    if resume_from is not None:
        ckpt = load_checkpoint(resume_from, model, optimizer=optimizer, map_location=device)
        start_epoch = int(ckpt.get("epoch", 0)) + 1
        best_iou = float(ckpt.get("best_iou", 0.0))

    writer = SummaryWriter(log_dir=str(checkpoint_dir / "tb_logs"))
    t_start = time.perf_counter()

    try:
        for epoch in range(start_epoch, cfg.epochs):
            model.train()
            running_loss = 0.0
            optimizer.zero_grad(set_to_none=True)

            for step, batch in enumerate(train_loader):
                pixels = batch["pixel_values"].to(device, non_blocking=True)
                labels = batch["labels"].to(device, non_blocking=True)

                with torch.amp.autocast("cuda", dtype=torch.float16, enabled=cfg.use_amp_fp16):
                    logits = model(pixels)
                    loss = criterion(logits, labels) / float(cfg.grad_accum_steps)

                scaler.scale(loss).backward()
                running_loss += float(loss.item()) * cfg.grad_accum_steps

                if (step + 1) % cfg.grad_accum_steps == 0 or (step + 1) == len(train_loader):
                    scaler.step(optimizer)
                    scaler.update()
                    optimizer.zero_grad(set_to_none=True)

            scheduler.step()
            avg_train_loss = running_loss / max(1, len(train_loader))
            writer.add_scalar("Loss/train", avg_train_loss, epoch)

            val_iou = 0.0
            avg_val_loss = avg_train_loss
            if val_loader is not None and len(val_loader) > 0:
                model.eval()
                val_loss_sum = 0.0
                ious = []
                with torch.inference_mode():
                    for batch in val_loader:
                        pixels = batch["pixel_values"].to(device, non_blocking=True)
                        labels = batch["labels"].to(device, non_blocking=True)
                        with torch.amp.autocast("cuda", dtype=torch.float16, enabled=cfg.use_amp_fp16):
                            logits = model(pixels)
                            v_loss = criterion(logits, labels)
                        val_loss_sum += float(v_loss.item())
                        preds = torch.argmax(logits, dim=1).cpu().numpy()
                        gts = labels.cpu().numpy()
                        for p, g in zip(preds, gts):
                            ious.append(compute_segmentation_metrics(p, g)["iou"])
                avg_val_loss = val_loss_sum / len(val_loader)
                val_iou = float(np.mean(ious)) if ious else 0.0
                writer.add_scalar("Loss/val", avg_val_loss, epoch)
                writer.add_scalar("Metrics/val_iou", val_iou, epoch)

            save_checkpoint(checkpoint_dir / "last_model.pt", model, optimizer, epoch, best_iou)
            if val_iou >= best_iou:
                best_iou = val_iou
                no_improve = 0
                save_checkpoint(checkpoint_dir / "best_model.pt", model, optimizer, epoch, best_iou)
            else:
                no_improve += 1
                if no_improve >= cfg.early_stopping_patience:
                    break
    finally:
        writer.close()
        clear_cuda_cache()

    diag = get_gpu_diagnostics(device)
    return {
        "best_val_iou": round(best_iou, 4),
        "training_seconds": round(time.perf_counter() - t_start, 2),
        "peak_vram_mb": diag.peak_vram_mb,
    }
