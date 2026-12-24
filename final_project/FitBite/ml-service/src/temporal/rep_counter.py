"""Repetition detection: hysteresis state machine on the smoothed elbow angle.

    READY (top) -> CURLING -> [peak reached] -> RETURNING -> READY  => one repetition

Noise cannot double-count a rep because (a) the angle is EMA-smoothed, (b) every phase change needs a
large (default 20 deg) excursion from the last extremum, (c) a rep only counts after the elbow reached
`count_flex_angle` AND came back to `return_angle`, and (d) the return phase must "crest" (stop rising)
for `crest_hold_seconds` before the rep is emitted.
"""
from __future__ import annotations

import math


class RepDetector:
    READY, CURLING, RETURNING = "ready", "curling", "returning"

    def __init__(self, ema_alpha=0.5, drop_delta=20.0, rise_delta=20.0, count_flex_angle=125.0,
                 return_angle=130.0, crest_hold_seconds=0.3, min_rep_seconds=0.6, max_rep_seconds=12.0):
        self.alpha = ema_alpha
        self.drop_delta, self.rise_delta = drop_delta, rise_delta
        self.count_flex, self.return_angle = count_flex_angle, return_angle
        self.crest_hold, self.min_rep, self.max_rep = crest_hold_seconds, min_rep_seconds, max_rep_seconds
        self.reset()

    @classmethod
    def from_config(cls, reps_cfg: dict) -> "RepDetector":
        return cls(reps_cfg["ema_alpha"], reps_cfg["drop_delta"], reps_cfg["rise_delta"],
                   reps_cfg["count_flex_angle"], reps_cfg["return_angle"], reps_cfg["crest_hold_seconds"],
                   reps_cfg["min_rep_seconds"], reps_cfg["max_rep_seconds"])

    def reset(self) -> None:
        self.state = self.READY
        self.smoothed: float | None = None
        self._top_a, self._top_idx, self._top_t = -math.inf, None, None
        self._start_idx = self._start_t = None
        self._bot_a, self._bot_idx, self._peaked = math.inf, None, False

    @property
    def anchor_idx(self):
        """Oldest frame index still needed to build the current/next rep."""
        return self._start_idx if self.state != self.READY else self._top_idx

    @property
    def phase(self) -> str:
        if self.state == self.READY:
            return "ready"
        if self.state == self.RETURNING:
            return "returning"
        if self._peaked and self.smoothed is not None and self.smoothed - self._bot_a <= 8.0:
            return "peak_contraction"
        return "returning" if self._peaked and self.smoothed - self._bot_a > 8.0 else "curling"

    def _set_top(self, a, idx, t):
        self._top_a, self._top_idx, self._top_t = a, idx, t

    def _begin_curl(self, a, idx):
        self.state = self.CURLING
        self._start_idx, self._start_t = self._top_idx, self._top_t
        self._bot_a, self._bot_idx, self._peaked = a, idx, a <= self.count_flex

    def update(self, angle: float, t: float, idx: int) -> dict | None:
        """Feed one frame. Returns an event dict when a repetition has just completed."""
        a = angle if self.smoothed is None else self.alpha * angle + (1 - self.alpha) * self.smoothed
        self.smoothed = a
        event = None

        if self.state == self.READY:
            if a > self._top_a:
                self._set_top(a, idx, t)
            elif a < self._top_a - self.drop_delta:
                self._begin_curl(a, idx)

        elif self.state == self.CURLING:
            if a < self._bot_a:
                self._bot_a, self._bot_idx = a, idx
                self._peaked = self._peaked or a <= self.count_flex
            elif a > self._bot_a + self.rise_delta:
                self._set_top(a, idx, t)
                if self._peaked:
                    self.state = self.RETURNING
                else:                       # aborted partial curl: not a repetition
                    self.state = self.READY

        elif self.state == self.RETURNING:
            if a > self._top_a:
                self._set_top(a, idx, t)
            elif a < self._top_a - self.drop_delta and self._top_a < self.return_angle:
                self._begin_curl(a, idx)    # fell again before recovering: restart from this top
            if self.state == self.RETURNING and self._top_a >= self.return_angle and t - self._top_t >= self.crest_hold:
                dur = self._top_t - self._start_t
                if dur >= self.min_rep:
                    event = {"start_idx": self._start_idx, "end_idx": self._top_idx, "start_t": self._start_t,
                             "end_t": self._top_t, "min_angle": self._bot_a}
                self.state = self.READY     # next rep starts from this crest

        if self.state != self.READY and self._start_t is not None and t - self._start_t > self.max_rep:
            self.state = self.READY
            self._set_top(a, idx, t)
        return event
