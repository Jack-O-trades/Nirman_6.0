"""Five-tier flood hazard classifier backed by YAML thresholds."""

from dataclasses import dataclass
from typing import Any, Dict

from config.settings import load_risk_thresholds

EXPERIMENTAL_WARNING = (
    "Experimental visual assessment based on research thresholds; "
    "not an official government flood warning."
)

ORDERED_LEVELS = ("normal", "attention", "caution", "warning", "alert")


@dataclass
class HazardClassification:
    """Classified flood hazard tier for a given water-area percentage."""

    hazard_level: str
    water_area_score: float
    threshold_source: str
    warning: str


def _resolve_camera_thresholds(camera_id: str) -> Dict[str, Dict[str, Any]]:
    cfg = load_risk_thresholds()
    defaults = cfg.get("default_thresholds", {})
    overrides = (cfg.get("camera_overrides") or {}).get(camera_id, {})

    merged: Dict[str, Dict[str, Any]] = {}
    for level in ORDERED_LEVELS:
        base = dict(defaults.get(level, {}))
        if level in overrides:
            base.update(overrides[level])
        merged[level] = base
    return merged


def classify_flood_hazard(
    water_area_percent: float,
    camera_id: str = "camera_001",
) -> HazardClassification:
    """Classify a water-area percentage into NORMAL, ATTENTION, CAUTION, WARNING, or ALERT."""
    thresholds = _resolve_camera_thresholds(camera_id)
    score = max(0.0, min(100.0, float(water_area_percent)))

    for level in ("normal", "attention", "caution", "warning"):
        tier = thresholds[level]
        min_v = float(tier.get("min_percent", 0.0))
        max_v = float(tier.get("max_percent", 100.0))
        if min_v <= score < max_v:
            return HazardClassification(
                hazard_level=str(tier.get("label", level.upper())),
                water_area_score=round(score, 2),
                threshold_source=f"risk_thresholds.yaml:{camera_id}",
                warning=EXPERIMENTAL_WARNING,
            )

    alert_tier = thresholds["alert"]
    return HazardClassification(
        hazard_level=str(alert_tier.get("label", "ALERT")),
        water_area_score=round(score, 2),
        threshold_source=f"risk_thresholds.yaml:{camera_id}",
        warning=EXPERIMENTAL_WARNING,
    )
