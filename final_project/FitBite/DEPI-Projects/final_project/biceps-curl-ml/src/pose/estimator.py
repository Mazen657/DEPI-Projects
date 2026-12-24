"""Pose estimation backends. MediaPipe is imported lazily so the rest of the stack works without it."""
from __future__ import annotations

from typing import Iterable, Protocol

import numpy as np

from src.config import resolve_path
from src.pose.landmarks import NUM_LANDMARKS, PoseFrame


class PoseEstimator(Protocol):
    def estimate(self, image_bgr: np.ndarray, timestamp_ms: int) -> PoseFrame | None: ...
    def close(self) -> None: ...


class MediaPipePoseEstimator:
    """MediaPipe Pose (legacy `solutions` API) with automatic fallback to the Tasks PoseLandmarker."""

    def __init__(self, pose_cfg: dict):
        import mediapipe as mp  # lazy import

        self._mp = mp
        self._last_ts = -1
        if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
            self._mode = "solutions"
            self._pose = mp.solutions.pose.Pose(
                static_image_mode=False,
                model_complexity=int(pose_cfg.get("model_complexity", 1)),
                min_detection_confidence=float(pose_cfg.get("min_detection_confidence", 0.5)),
                min_tracking_confidence=float(pose_cfg.get("min_tracking_confidence", 0.5)),
            )
        else:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            model_path = resolve_path(pose_cfg.get("landmarker_model_path", "models/pose/pose_landmarker_lite.task"))
            if not model_path.exists():
                raise FileNotFoundError(
                    f"PoseLandmarker model not found at {model_path}. Download pose_landmarker_lite.task "
                    "from the MediaPipe model page (see README) and place it there."
                )
            opts = vision.PoseLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
                running_mode=vision.RunningMode.VIDEO,
                min_pose_detection_confidence=float(pose_cfg.get("min_detection_confidence", 0.5)),
                min_tracking_confidence=float(pose_cfg.get("min_tracking_confidence", 0.5)),
            )
            self._mode = "tasks"
            self._pose = vision.PoseLandmarker.create_from_options(opts)

    def estimate(self, image_bgr: np.ndarray, timestamp_ms: int) -> PoseFrame | None:
        h, w = image_bgr.shape[:2]
        rgb = np.ascontiguousarray(image_bgr[..., ::-1])
        if self._mode == "solutions":
            res = self._pose.process(rgb)
            if not res.pose_landmarks:
                return None
            lm = res.pose_landmarks.landmark
        else:
            ts = max(int(timestamp_ms), self._last_ts + 1)  # Tasks API needs strictly increasing timestamps
            self._last_ts = ts
            mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
            res = self._pose.detect_for_video(mp_image, ts)
            if not res.pose_landmarks:
                return None
            lm = res.pose_landmarks[0]
        xy = np.array([[p.x, p.y] for p in lm][:NUM_LANDMARKS])
        vis = np.array([getattr(p, "visibility", 1.0) or 0.0 for p in lm][:NUM_LANDMARKS])
        return PoseFrame(xy, vis, aspect=w / float(h))

    def close(self) -> None:
        try:
            self._pose.close()
        except Exception:  # pragma: no cover
            pass


class ReplayPoseEstimator:
    """Returns pre-computed poses in order, ignoring the image. Used for tests and benchmarks."""

    def __init__(self, poses: Iterable[PoseFrame | None]):
        self._it = iter(poses)

    def estimate(self, image_bgr, timestamp_ms):
        return next(self._it, None)

    def close(self) -> None:
        pass


def create_estimator(pose_cfg: dict) -> PoseEstimator:
    backend = pose_cfg.get("backend", "mediapipe")
    if backend == "mediapipe":
        return MediaPipePoseEstimator(pose_cfg)
    raise ValueError(f"Unknown pose backend: {backend}")
