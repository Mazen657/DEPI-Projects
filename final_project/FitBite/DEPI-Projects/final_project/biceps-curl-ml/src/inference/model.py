"""Error classifiers. A trained model bundle (joblib) is preferred; a transparent rule-based
fallback keeps the service usable before any model has been trained."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np

from src.config import resolve_path
from src.features.extractor import FEATURE_NAMES, features_to_dict
from src.utils import sigmoid


def positive_proba(estimator, X: np.ndarray) -> np.ndarray:
    """Return (n_samples, n_classes) probability of the positive label for a multi-output estimator."""
    proba = estimator.predict_proba(X)
    if isinstance(proba, list):
        cols = []
        for p, cls in zip(proba, estimator.classes_ if hasattr(estimator, "classes_") else [None] * len(proba)):
            if p.shape[1] == 1:   # only one class seen during training
                only = cls[0] if cls is not None else 0
                cols.append(np.full(len(p), 1.0 if only == 1 else 0.0))
            else:
                cols.append(p[:, 1])
        return np.column_stack(cols)
    return np.asarray(proba)


class _Base:
    version = "unknown"
    classes: list[str]
    thresholds: dict[str, float]

    def detect(self, probs: dict[str, float]) -> list[str]:
        return [c for c in self.classes if probs.get(c, 0.0) >= self.thresholds[c]]

    def info(self) -> dict:
        return {"model_version": self.version, "classes": self.classes, "thresholds": self.thresholds,
                "feature_version": getattr(self, "feature_version", None), "type": getattr(self, "kind", None)}


class TrainedClassifier(_Base):
    kind = "trained"

    def __init__(self, bundle: dict, cfg: dict):
        self.estimator = bundle["estimator"]
        self.classes = list(bundle["classes"])
        self.feature_names = list(bundle["feature_names"])
        self.feature_version = bundle.get("feature_version")
        self.version = bundle.get("version", "trained")
        self.model_type = bundle.get("model_type")
        default = cfg["model"].get("default_threshold", 0.5)
        learned = bundle.get("thresholds", {})
        override = cfg["model"].get("thresholds", {}) or {}
        self.thresholds = {c: float(override.get(c, learned.get(c, default))) for c in self.classes}
        self._order = [FEATURE_NAMES.index(n) for n in self.feature_names]

    def predict_proba(self, feature_vec: np.ndarray) -> dict[str, float]:
        x = np.asarray(feature_vec, dtype=float)[self._order].reshape(1, -1)
        p = positive_proba(self.estimator, x)[0]
        return {c: float(v) for c, v in zip(self.classes, p)}


class RuleBasedClassifier(_Base):
    """Soft threshold rules over the engineered features (also a sanity baseline for the ML model)."""

    kind = "rule_based"
    version = "rule-based-1"
    feature_version = None

    def __init__(self, cfg: dict):
        self.classes = list(cfg["classes"])
        self.r = cfg["rule_based"]
        d = cfg["model"].get("default_threshold", 0.5)
        ov = cfg["model"].get("thresholds", {}) or {}
        self.thresholds = {c: float(ov.get(c, d)) for c in self.classes}

    def _s(self, name, x, sign=1.0):
        r = self.r[name]
        return float(sigmoid(sign * (x - r["center"]) / r["scale"]))

    def predict_proba(self, feature_vec: np.ndarray) -> dict[str, float]:
        f = features_to_dict(feature_vec)
        return {
            "elbow_drift": self._s("elbow_perp_maxdev", f["elbow_perp_maxdev"]),
            "body_swing": self._s("torso_angle_range", f["torso_angle_range"]),
            "incomplete_rom": max(self._s("elbow_angle_min", f["elbow_angle_min"]),
                                  self._s("elbow_angle_max", f["elbow_angle_max"], -1.0)),
            "excessive_speed": self._s("active_duration", f["active_duration"], -1.0),
        }


def load_classifier(cfg: dict, path: str | Path | None = None):
    p = resolve_path(path or cfg["model"]["path"])
    if p.exists():
        bundle = joblib.load(p)
        if bundle.get("feature_version") not in (None, cfg["features"]["version"]):
            raise RuntimeError(f"Model feature version {bundle.get('feature_version')} != code {cfg['features']['version']}")
        return TrainedClassifier(bundle, cfg)
    if cfg["model"].get("allow_rule_based_fallback", True):
        return RuleBasedClassifier(cfg)
    raise FileNotFoundError(f"Model file not found: {p}")


def read_metadata(cfg: dict) -> dict:
    meta = resolve_path(cfg["model"]["path"]).with_name("model_metadata.json")
    return json.loads(meta.read_text()) if meta.exists() else {}
