"""Per-session analysis pipeline:

pose -> validity check -> arm selection -> elbow angle -> repetition detection -> feature extraction
-> ML error detection -> scoring -> feedback. One instance == one isolated session.
"""
from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from src.config import load_config
from src.feedback.generator import POSE_UNCLEAR_MESSAGE, FeedbackEngine
from src.features.extractor import FEATURE_VERSION, elbow_angle, window_features
from src.inference.model import load_classifier
from src.pose.landmarks import SIDES, PoseFrame
from src.scoring.scorer import RepScorer
from src.temporal.buffer import FrameRecord, TemporalBuffer
from src.temporal.rep_counter import RepDetector
from src.utils import LatencyTracker


@dataclass
class RepResult:
    rep_id: int
    start_t: float
    end_t: float
    features: np.ndarray
    probs: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)   # [{"type", "confidence"}]
    score: float | None = None
    components: dict = field(default_factory=dict)

    def to_event(self) -> dict:
        return {"rep_id": self.rep_id, "score": None if self.score is None else round(self.score, 1),
                "errors": self.errors, "duration_s": round(self.end_t - self.start_t, 2),
                "components": self.components}


class AnalysisPipeline:
    def __init__(self, config: dict | None = None, classifier=None, session_id: str | None = None,
                 run_inference: bool = True):
        self.cfg = config or load_config()
        self.session_id = session_id
        self.classifier = (classifier or load_classifier(self.cfg)) if run_inference else None
        self.detector = RepDetector.from_config(self.cfg["reps"])
        self.scorer = RepScorer(self.cfg["scoring"])
        self.feedback = FeedbackEngine(self.cfg["feedback"])
        self.buffer = TemporalBuffer()
        self.latency = LatencyTracker()
        side = self.cfg["pose"].get("side", "auto")
        self.side: str | None = side if side in SIDES else None
        self._votes = np.zeros(2)
        self._n_valid = 0
        self._idx = 0
        self._last_t = -np.inf
        self._bad_streak = 0
        self.reps: list[RepResult] = []
        self.last_errors: list[dict] = []
        self.last_score: float | None = None
        self.frames_processed = 0
        self.frames_rejected = 0

    # ------------------------------------------------------------------ public
    @property
    def rep_count(self) -> int:
        return len(self.reps)

    def process_pose(self, pose: PoseFrame | None, t: float) -> dict:
        t0 = time.perf_counter()
        res = self._process(pose, float(t))
        ms = (time.perf_counter() - t0) * 1000.0
        self.latency.add(ms)
        res["latency_ms"] = round(ms, 2)
        return res

    def summary(self) -> dict:
        scores = [r.score for r in self.reps if r.score is not None]
        counts = Counter(e["type"] for r in self.reps for e in r.errors)
        good = sum(1 for r in self.reps if r.score is not None and r.score >= self.cfg["scoring"]["good_rep_score"] and not r.errors)
        return {
            "session_id": self.session_id, "total_reps": self.rep_count,
            "average_score": round(float(np.mean(scores)), 1) if scores else None,
            "good_reps": good, "incorrect_reps": self.rep_count - good,
            "most_common_error": counts.most_common(1)[0][0] if counts else None,
            "error_counts": dict(counts), "model_version": getattr(self.classifier, "version", None),
            "frames_processed": self.frames_processed, "frames_rejected": self.frames_rejected,
            "latency": self.latency.stats(),
        }

    # ----------------------------------------------------------------- internal
    def _process(self, pose: PoseFrame | None, t: float) -> dict:
        if t <= self._last_t:   # out-of-order / duplicate timestamp
            self.frames_rejected += 1
            return self._snapshot(t, pose_ok=True, note="stale_frame")
        if pose is None:
            return self._low_confidence(t)
        xy, vis = pose.arm_arrays()
        min_vis = float(self.cfg["pose"]["min_visibility"])
        side_ok = vis.min(axis=1) >= min_vis   # (2,) per side: all four joints visible

        if self.side is None:   # calibrate: lock onto the arm that is best visible
            if not side_ok.any():
                return self._low_confidence(t)
            self._votes += vis.mean(axis=1)
            self._n_valid += 1
            self._store(t, xy)
            if self._n_valid >= int(self.cfg["pose"]["side_lock_frames"]):
                self.side = SIDES[int(np.argmax(self._votes))]
            return self._snapshot(t, pose_ok=True, calibrating=self.side is None)

        si = SIDES.index(self.side)
        if not side_ok[si]:
            return self._low_confidence(t)
        self._bad_streak = 0
        rec = self._store(t, xy)
        angle = float(elbow_angle(xy[si]))
        rec.angle = angle
        event = self.detector.update(angle, t, rec.idx)
        rep_event = self._complete_rep(event) if event else None
        self.buffer.trim_before(self.detector.anchor_idx)
        return self._snapshot(t, pose_ok=True, rep_event=rep_event, angle=self.detector.smoothed)

    def _store(self, t: float, xy: np.ndarray) -> FrameRecord:
        rec = FrameRecord(idx=self._idx, t=t, xy=xy)
        self._idx += 1
        self._last_t = t
        self.frames_processed += 1
        self.buffer.append(rec)
        return rec

    def _complete_rep(self, ev: dict) -> dict | None:
        si = SIDES.index(self.side)
        seg = self.buffer.slice(ev["start_idx"], ev["end_idx"])
        if len(seg) < int(self.cfg["features"]["min_frames"]):
            return None
        kp = np.stack([r.xy[si] for r in seg])
        ts = np.array([r.t for r in seg])
        feats = window_features(kp, ts, int(self.cfg["features"]["smoothing_window"]))
        rep = RepResult(rep_id=self.rep_count + 1, start_t=float(ts[0]), end_t=float(ts[-1]), features=feats)
        probs = self.classifier.predict_proba(feats) if self.classifier else {}
        detected = self.classifier.detect(probs) if self.classifier else []
        sc = self.scorer.score(feats, probs)
        rep.probs = probs
        rep.errors = sorted(({"type": e, "confidence": round(probs[e], 3)} for e in detected), key=lambda d: -d["confidence"])
        rep.score, rep.components = sc.total, sc.components
        self.reps.append(rep)
        self.last_errors, self.last_score = rep.errors, rep.score
        if self.classifier:
            self.feedback.on_rep(detected, ev["end_t"])
        return rep.to_event()

    def _low_confidence(self, t: float) -> dict:
        self.frames_rejected += 1
        self._bad_streak += 1
        warn = self._bad_streak >= int(self.cfg["pose"]["low_confidence_frames_before_warning"])
        return self._snapshot(t, pose_ok=False, warn=warn)

    def _snapshot(self, t: float, pose_ok: bool, rep_event=None, angle=None, calibrating=False,
                  warn=False, note=None) -> dict:
        if not pose_ok:
            phase, status = "no_pose", "Pose unclear"
        elif calibrating:
            phase, status = "calibrating", "Calibrating"
        else:
            phase, status = self.detector.phase, self.scorer.status(self.last_score)
        message = POSE_UNCLEAR_MESSAGE if (not pose_ok and warn) else self.feedback.current(t)
        scores = [r.score for r in self.reps]
        return {
            "type": "result", "protocol_version": self.cfg["protocol_version"], "session_id": self.session_id,
            "timestamp_s": round(t, 3), "rep_count": self.rep_count, "phase": phase, "status": status,
            "score": None if self.last_score is None else int(round(self.last_score)),
            "avg_score": int(round(float(np.mean(scores)))) if scores else None,
            "errors": list(self.last_errors), "feedback": message, "pose_ok": pose_ok,
            "elbow_angle": None if angle is None else round(float(angle), 1), "side": self.side,
            "rep_event": rep_event, "note": note,
        }
