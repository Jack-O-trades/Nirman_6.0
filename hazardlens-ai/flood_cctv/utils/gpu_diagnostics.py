"""CLI and programmatic GPU diagnostics utility."""

import json
from models.gpu_manager import get_gpu_diagnostics


def format_diagnostics_report() -> str:
    """Return a formatted JSON diagnostics report for the current system."""
    status = get_gpu_diagnostics()
    return json.dumps(status.to_dict(), indent=2)


if __name__ == "__main__":
    print("=== HazardLens Flood CCTV GPU Diagnostics ===")
    print(format_diagnostics_report())
