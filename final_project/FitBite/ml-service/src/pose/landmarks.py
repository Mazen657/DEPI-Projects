"""Landmark conventions (MediaPipe Pose 33-point topology) and the PoseFrame container."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

NUM_LANDMARKS = 33
SIDES = ("left", "right")
ARM_JOINTS = ("shoulder", "elbow", "wrist", "hip")
# indices into the 33 landmark array: shoulder, elbow, wrist, hip
ARM_INDICES = {"left": (11, 13, 15, 23), "right": (12, 14, 16, 24)}
SH, EL, WR, HP = 0, 1, 2, 3


@dataclass
class PoseFrame:
    """One detected person. xy is normalised image coords (x/width, y/height)."""

    xy: np.ndarray          # (33, 2)
    visibility: np.ndarray  # (33,)
    aspect: float = 1.0     # image width / height

    def __post_init__(self):
        self.xy = np.asarray(self.xy, dtype=float).reshape(NUM_LANDMARKS, 2)
        self.visibility = np.asarray(self.visibility, dtype=float).reshape(NUM_LANDMARKS)
        self.aspect = float(self.aspect) if self.aspect and self.aspect > 0 else 1.0

    def arm_arrays(self) -> tuple[np.ndarray, np.ndarray]:
        """Return (xy[2,4,2], vis[2,4]) for (left,right) x (shoulder,elbow,wrist,hip).

        x is multiplied by the aspect ratio so both axes use the same unit
        (image heights); otherwise joint angles would be distorted.
        """
        idx = np.array([ARM_INDICES["left"], ARM_INDICES["right"]])
        xy = self.xy[idx].copy()
        xy[..., 0] *= self.aspect
        return xy, self.visibility[idx]

    @classmethod
    def from_list(cls, landmarks, aspect: float = 1.0) -> "PoseFrame":
        a = np.asarray(landmarks, dtype=float)
        if a.shape != (NUM_LANDMARKS, 3):
            raise ValueError(f"landmarks must be shape (33, 3) [x, y, visibility], got {a.shape}")
        return cls(a[:, :2], a[:, 2], aspect)
