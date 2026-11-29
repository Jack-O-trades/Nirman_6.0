"""Tests for GPU diagnostics and CUDA training enforcement."""

import sys
from pathlib import Path
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models.gpu_manager import get_gpu_diagnostics, get_inference_device, require_cuda_for_training


def test_gpu_diagnostics_fields():
    diag = get_gpu_diagnostics()
    assert diag.pytorch_version == torch.__version__
    assert isinstance(diag.cuda_available, bool)
    assert diag.selected_device in {"cuda:0", "cpu"}


def test_training_cuda_enforcement():
    if torch.cuda.is_available():
        dev = require_cuda_for_training()
        assert dev.type == "cuda"
    else:
        with pytest.raises(RuntimeError, match="CUDA GPU is required for training"):
            require_cuda_for_training()


def test_inference_device_cpu_fallback():
    dev = get_inference_device(prefer_gpu=False)
    assert dev.type == "cpu"
