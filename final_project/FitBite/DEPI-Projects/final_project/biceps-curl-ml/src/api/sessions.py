from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field

import numpy as np

from src.pipeline import AnalysisPipeline
from src.pose.landmarks import PoseFrame


class SessionError(Exception):
    def __init__(self, code: str, detail: str, status: int = 400):
        super().__init__(detail)
        self.code, self.detail, self.status = code, detail, status


@dataclass
class Session:
    session_id: str
    exercise: str
    camera: dict
    pipeline: AnalysisPipeline
    estimator_factory: object
    allow_landmarks: bool
    model_version: str
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)
    status: str = "active"
    dropped_frames: int = 0
    _estimator: object = None
    _t0: float | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def info(self) -> dict:
        s = self.pipeline.summary()
        return {"session_id": self.session_id, "exercise": self.exercise, "start_time": self.created_at,
                "camera": self.camera, "model_version": self.model_version, "status": self.status,
                "rep_count": s["total_reps"], "aggregate_score": s["average_score"],
                "detected_errors": s["error_counts"], "dropped_frames": self.dropped_frames}

    def process(self, msg: dict) -> dict:
        """Runs in a worker thread. Pose estimation always happens server-side."""
        with self.lock:
            self.last_active = time.time()
            ts_ms = float(msg["timestamp"])
            if self._t0 is None:
                self._t0 = ts_ms
            t = (ts_ms - self._t0) / 1000.0
            pose = None
            if msg.get("landmarks") is not None:
                if not self.allow_landmarks:
                    raise SessionError("landmarks_disabled", "Client-supplied landmarks are disabled on this server.")
                pose = PoseFrame.from_list(msg["landmarks"], msg.get("aspect") or 1.0)
            elif msg.get("image"):
                pose = self._estimate(msg["image"], ts_ms)
            else:
                raise SessionError("bad_frame", "frame needs 'image' (base64) or 'landmarks'.")
            res = self.pipeline.process_pose(pose, t)
            res.update({"frame_id": msg["frame_id"], "timestamp": msg["timestamp"], "dropped_frames": self.dropped_frames})
            return res

    def _estimate(self, b64: str, ts_ms: float):
        import base64

        import cv2

        try:
            raw = np.frombuffer(base64.b64decode(b64, validate=False), dtype=np.uint8)
            img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        except Exception as exc:
            raise SessionError("bad_image", f"could not decode image: {exc}")
        if img is None:
            raise SessionError("bad_image", "image is not a valid JPEG/PNG.")
        if self._estimator is None:
            self._estimator = self.estimator_factory()
        return self._estimator.estimate(img, int(ts_ms))

    def close(self) -> None:
        self.status = "ended"
        if self._estimator is not None:
            self._estimator.close()
            self._estimator = None


class SessionManager:
    def __init__(self, cfg: dict, classifier, estimator_factory):
        self.cfg, self.classifier, self.estimator_factory = cfg, classifier, estimator_factory
        self._s: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, session_id: str | None = None, exercise: str = "biceps_curl", camera: dict | None = None) -> Session:
        if exercise != self.cfg["exercise"]:
            raise SessionError("unsupported_exercise", f"Only '{self.cfg['exercise']}' is supported.")
        with self._lock:
            self._expire()
            sid = session_id or uuid.uuid4().hex[:12]
            if sid in self._s:
                return self._s[sid]
            if len(self._s) >= int(self.cfg["api"]["max_sessions"]):
                raise SessionError("too_many_sessions", "Session limit reached.", 429)
            pipe = AnalysisPipeline(self.cfg, classifier=self.classifier, session_id=sid)
            s = Session(sid, exercise, camera or {}, pipe, self.estimator_factory, bool(self.cfg["api"]["allow_client_landmarks"]),
                        getattr(self.classifier, "version", "unknown"))
            self._s[sid] = s
            return s

    def get(self, sid: str) -> Session:
        s = self._s.get(sid)
        if s is None:
            raise SessionError("not_found", f"Unknown session '{sid}'.", 404)
        return s

    def delete(self, sid: str) -> None:
        s = self._s.pop(sid, None)
        if s:
            s.close()

    def _expire(self) -> None:
        ttl, now = float(self.cfg["api"]["session_ttl_seconds"]), time.time()
        for sid in [k for k, v in self._s.items() if now - v.last_active > ttl]:
            self._s.pop(sid).close()

    def __len__(self) -> int:
        return len(self._s)
