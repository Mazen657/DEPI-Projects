"""Short, actionable, rate-limited feedback."""
from __future__ import annotations

from collections import deque

POSE_UNCLEAR_MESSAGE = "Pose not detected clearly. Please move into the camera frame."


class FeedbackEngine:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.messages = cfg["messages"]
        self.priority = cfg["priority"]
        self._recent: deque[set] = deque(maxlen=max(1, int(cfg.get("window", 1))))
        self._last_sent: dict[str, float] = {}
        self._current: str = ""
        self._current_t: float = -1e9

    def on_rep(self, detected: list[str], t: float) -> str | None:
        """Register the errors of a finished rep. Returns a newly emitted message or None."""
        self._recent.append(set(detected))
        need = int(self.cfg.get("min_hits", 1))
        active = [e for e in self.priority if sum(e in s for s in self._recent) >= need]
        cooldown = float(self.cfg["cooldown_seconds"])
        candidates = [(self.messages[e], e) for e in active] or [(self.cfg["positive_message"], "_positive")]
        for msg, key in candidates:
            if t - self._last_sent.get(msg, -1e9) >= cooldown:
                self._last_sent[msg] = t
                self._current, self._current_t = msg, t
                return msg
        return None  # everything is cooling down: keep showing the current message until it expires

    def current(self, t: float) -> str:
        return self._current if t - self._current_t <= float(self.cfg["hold_seconds"]) else ""

    def reset(self) -> None:
        self.__init__(self.cfg)
