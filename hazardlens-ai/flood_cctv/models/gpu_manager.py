"""CUDA GPU memory management and device selection for GTX 1650 (4GB VRAM)."""

import gc
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional

import torch


@dataclass
class GPUStatus:
    """Snapshot of CUDA and PyTorch device diagnostics."""

    cuda_available: bool
    gpu_name: Optional[str]
    pytorch_version: str
    cuda_version: Optional[str]
    total_vram_mb: float
    allocated_vram_mb: float
    peak_vram_mb: float
    selected_device: str
    diagnostic_message: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def get_inference_device(prefer_gpu: bool = True) -> torch.device:
    """Return CUDA device when available; falls back to CPU only for inference."""
    if prefer_gpu and torch.cuda.is_available():
        return torch.device("cuda:0")
    return torch.device("cpu")


def require_cuda_for_training() -> torch.device:
    """Enforce CUDA availability for model training (no silent CPU fallback)."""
    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA GPU is required for training, but torch.cuda.is_available() is False. "
            f"Detected PyTorch={torch.__version__}, CUDA={torch.version.cuda}. "
            "Install a CUDA-enabled PyTorch build compatible with your NVIDIA GTX 1650 driver, e.g.: "
            "pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124"
        )
    return torch.device("cuda:0")


def get_gpu_diagnostics(selected_device: Optional[torch.device] = None) -> GPUStatus:
    """Collect real-time PyTorch & CUDA memory diagnostics."""
    cuda_ok = torch.cuda.is_available()
    device = selected_device or get_inference_device(prefer_gpu=True)

    if cuda_ok:
        idx = device.index if device.type == "cuda" and device.index is not None else 0
        props = torch.cuda.get_device_properties(idx)
        total_mb = round(props.total_memory / (1024 ** 2), 2)
        alloc_mb = round(torch.cuda.memory_allocated(idx) / (1024 ** 2), 2)
        peak_mb = round(torch.cuda.max_memory_allocated(idx) / (1024 ** 2), 2)
        msg = f"CUDA active on {props.name} ({total_mb:.0f} MB VRAM)."
        return GPUStatus(
            cuda_available=True,
            gpu_name=props.name,
            pytorch_version=torch.__version__,
            cuda_version=torch.version.cuda,
            total_vram_mb=total_mb,
            allocated_vram_mb=alloc_mb,
            peak_vram_mb=peak_mb,
            selected_device=str(device),
            diagnostic_message=msg,
        )

    return GPUStatus(
        cuda_available=False,
        gpu_name=None,
        pytorch_version=torch.__version__,
        cuda_version=torch.version.cuda,
        total_vram_mb=0.0,
        allocated_vram_mb=0.0,
        peak_vram_mb=0.0,
        selected_device=str(device),
        diagnostic_message=(
            "CUDA unavailable in current PyTorch environment. "
            "Inference will use CPU fallback; training is blocked until CUDA PyTorch is installed."
        ),
    )


def reset_peak_memory() -> None:
    """Reset CUDA peak memory tracker when CUDA is available."""
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()


def clear_cuda_cache() -> None:
    """Release unused cached GPU memory and run Python garbage collection."""
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
