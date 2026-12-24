from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class FrameRecord:
    idx: int            # absolute index of an accepted frame
    t: float            # seconds
    xy: np.ndarray      # (2, 4, 2) left/right arm keypoints
    angle: float | None = None


class TemporalBuffer:
    """Keeps recent accepted frames so a finished repetition can be sliced out for feature extraction."""

    def __init__(self, max_frames: int = 2000):
        self.records: list[FrameRecord] = []
        self.max_frames = max_frames

    def append(self, rec: FrameRecord) -> None:
        self.records.append(rec)
        if len(self.records) > self.max_frames:
            del self.records[: len(self.records) - self.max_frames]

    def slice(self, start_idx: int, end_idx: int) -> list[FrameRecord]:
        return [r for r in self.records if start_idx <= r.idx <= end_idx]

    def trim_before(self, idx: int | None) -> None:
        if idx is None:
            return
        i = 0
        while i < len(self.records) and self.records[i].idx < idx:
            i += 1
        if i:
            del self.records[:i]

    def __len__(self) -> int:
        return len(self.records)
