"""Visualization helpers: base64 PNG encoding and Matplotlib trend plots."""

import base64
import io
from pathlib import Path
from typing import Any, Dict, List

import cv2
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def encode_rgb_to_data_url(image_rgb: np.ndarray) -> str:
    """Encode an RGB numpy array as a PNG base64 data URL."""
    bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)
    ok, buf = cv2.imencode(".png", bgr)
    if not ok:
        raise ValueError("Failed to encode RGB image to PNG.")
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def encode_binary_mask_to_data_url(binary_mask: np.ndarray) -> str:
    """Encode a 0/1 binary mask as a visible high-contrast PNG data URL."""
    vis = (binary_mask > 0).astype(np.uint8) * 255
    ok, buf = cv2.imencode(".png", vis)
    if not ok:
        raise ValueError("Failed to encode binary mask to PNG.")
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def generate_trend_chart_data_url(
    timeline: List[Dict[str, Any]],
    output_path: Path | None = None,
) -> str:
    """Render a water-area ratio vs. time chart and return it as a PNG data URL."""
    times = [pt["timestamp_seconds"] for pt in timeline]
    raw_vals = [pt["raw_water_area_ratio"] for pt in timeline]
    smooth_vals = [pt["smoothed_water_area_ratio"] for pt in timeline]

    fig, ax = plt.subplots(figsize=(6.4, 2.8), dpi=130)
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#111827")

    ax.plot(times, raw_vals, color="#64748b", linestyle="--", linewidth=1.2, label="Raw Ratio (%)")
    ax.plot(times, smooth_vals, color="#38bdf8", linewidth=2.2, marker="o", markersize=4, label="Smoothed Ratio (%)")

    for thresh, color, lbl in [
        (14, "#eab308", "Attention 14%"),
        (21, "#f97316", "Caution 21%"),
        (28, "#ef4444", "Warning 28%"),
        (35, "#dc2626", "Alert 35%"),
    ]:
        ax.axhline(thresh, color=color, linestyle=":", linewidth=0.9, alpha=0.65, label=lbl)

    ax.set_title("Water-Area Ratio Over Video Time", color="#f8fafc", fontsize=10, fontweight="bold")
    ax.set_xlabel("Time (s)", color="#94a3b8", fontsize=8)
    ax.set_ylabel("Water Area (%)", color="#94a3b8", fontsize=8)
    ax.tick_params(colors="#94a3b8", labelsize=8)
    ax.grid(color="#1e293b", linestyle="-", linewidth=0.6)
    ax.legend(loc="upper left", fontsize=6.5, frameon=True, facecolor="#0f172a", edgecolor="#334155", labelcolor="#cbd5e1", ncol=2)

    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_path, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)

    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"
