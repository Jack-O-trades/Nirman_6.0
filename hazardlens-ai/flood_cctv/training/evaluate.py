"""Segmentation and hazard-classification evaluation metrics."""

from typing import Any, Dict, Sequence

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support


def compute_segmentation_metrics(pred_mask: np.ndarray, gt_mask: np.ndarray) -> Dict[str, float]:
    """Compute IoU, Dice, pixel precision, recall, and F1 on binary water masks."""
    pred = (pred_mask > 0).astype(np.uint8)
    gt = (gt_mask > 0).astype(np.uint8)

    tp = int(np.sum((pred == 1) & (gt == 1)))
    fp = int(np.sum((pred == 1) & (gt == 0)))
    fn = int(np.sum((pred == 0) & (gt == 1)))

    iou = tp / float(tp + fp + fn) if (tp + fp + fn) > 0 else 1.0
    dice = (2.0 * tp) / float(2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 1.0
    precision = tp / float(tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / float(tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2.0 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "iou": round(iou, 4),
        "dice": round(dice, 4),
        "pixel_precision": round(precision, 4),
        "pixel_recall": round(recall, 4),
        "pixel_f1": round(f1, 4),
    }


def compute_classification_metrics(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    labels: Sequence[str] = ("NORMAL", "ATTENTION", "CAUTION", "WARNING", "ALERT"),
) -> Dict[str, Any]:
    """Compute accuracy, macro/weighted precision/recall/F1, and confusion matrix."""
    if not y_true:
        return {"status": "unavailable", "reason": "No ground-truth hazard labels provided."}

    acc = float(accuracy_score(y_true, y_pred))
    prec, rec, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=list(labels), average="weighted", zero_division=0
    )
    cm = confusion_matrix(y_true, y_pred, labels=list(labels)).tolist()

    return {
        "accuracy": round(acc, 4),
        "weighted_precision": round(float(prec), 4),
        "weighted_recall": round(float(rec), 4),
        "weighted_f1": round(float(f1), 4),
        "labels": list(labels),
        "confusion_matrix": cm,
    }
