"""Movement-quality score (0-100). It describes exercise-form quality under this system's criteria;
it is NOT a medical or biomechanical health measure."""
from __future__ import annotations

from dataclasses import dataclass

from src.features.extractor import features_to_dict
from src.utils import clip01

# which ML error reduces which component
COMPONENT_ERROR = {"range_of_motion": "incomplete_rom", "elbow_stability": "elbow_drift",
                   "body_stability": "body_swing", "movement_control": "excessive_speed"}


@dataclass
class RepScore:
    total: float
    components: dict[str, float]


class RepScorer:
    def __init__(self, cfg: dict):
        self.c = cfg

    def components(self, features) -> dict[str, float]:
        f = features_to_dict(features) if not isinstance(features, dict) else features
        c = self.c
        r = c["rom"]
        flex = clip01((r["flex_bad"] - f["elbow_angle_min"]) / (r["flex_bad"] - r["flex_good"]))
        ext = clip01((f["elbow_angle_max"] - r["ext_bad"]) / (r["ext_good"] - r["ext_bad"]))
        rom = r["flex_weight"] * flex + (1 - r["flex_weight"]) * ext
        e = c["elbow"]
        elbow = 1 - clip01((f["elbow_perp_maxdev"] - e["ok"]) / (e["bad"] - e["ok"]))
        b = c["body"]
        body = 1 - clip01((f["torso_angle_range"] - b["ok"]) / (b["bad"] - b["ok"]))
        k = c["control"]
        control = clip01((f["active_duration"] - k["bad_duration"]) / (k["good_duration"] - k["bad_duration"]))
        return {"range_of_motion": rom, "elbow_stability": elbow, "body_stability": body, "movement_control": control}

    def score(self, features, probs: dict[str, float] | None = None) -> RepScore:
        comps = self.components(features)
        probs = probs or {}
        pen = self.c["ml_penalty"]
        adj = {k: v * (1 - pen * float(probs.get(COMPONENT_ERROR[k], 0.0))) for k, v in comps.items()}
        w = self.c["weights"]
        total = 100.0 * sum(w[k] * adj[k] for k in w) / sum(w.values())
        return RepScore(total=float(max(0.0, min(100.0, total))), components={k: round(v * 100, 1) for k, v in adj.items()})

    def status(self, score: float | None) -> str:
        if score is None:
            return "Ready"
        bands = self.c["status_bands"]
        return "Good" if score >= bands["good"] else "Fair" if score >= bands["fair"] else "Needs improvement"
