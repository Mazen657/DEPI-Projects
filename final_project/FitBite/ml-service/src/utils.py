from __future__ import annotations

from collections import deque

import numpy as np


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50, 50)))


def clip01(x):
    return float(np.clip(x, 0.0, 1.0))


class LatencyTracker:
    """Rolling per-frame latency statistics (milliseconds)."""

    def __init__(self, maxlen: int = 5000):
        self._v: deque[float] = deque(maxlen=maxlen)

    def add(self, ms: float) -> None:
        self._v.append(float(ms))

    def stats(self) -> dict:
        if not self._v:
            return {"count": 0, "mean_ms": None, "p50_ms": None, "p95_ms": None, "max_ms": None, "max_fps": None}
        a = np.asarray(self._v)
        mean = float(a.mean())
        return {"count": int(a.size), "mean_ms": mean, "p50_ms": float(np.percentile(a, 50)),
                "p95_ms": float(np.percentile(a, 95)), "max_ms": float(a.max()),
                "max_fps": float(1000.0 / mean) if mean > 0 else None}
