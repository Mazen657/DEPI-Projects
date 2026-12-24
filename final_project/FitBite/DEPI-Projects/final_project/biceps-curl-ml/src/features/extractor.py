"""Feature engineering from tracked-arm keypoints.

Input keypoints have shape (T, 4, 2) = (shoulder, elbow, wrist, hip) in isotropic image units.
All spatial features are divided by the torso length (shoulder-hip distance) so they do not
depend on user height, camera distance or resolution. Features are range/extremum based so they
are largely insensitive to how long the user rests before/after the repetition.
"""
from __future__ import annotations

import numpy as np

from src.pose.landmarks import EL, HP, SH, WR

FEATURE_VERSION = "1.0"

FEATURE_NAMES: list[str] = [
    "elbow_angle_min", "elbow_angle_max", "elbow_angle_range", "elbow_angle_start", "elbow_angle_end",
    "shoulder_angle_max", "shoulder_angle_range",
    "torso_angle_range", "torso_angle_maxdev",
    "elbow_perp_range", "elbow_perp_maxdev", "elbow_along_range",
    "wrist_along_min", "wrist_perp_range",
    "shoulder_disp_x", "shoulder_disp_y", "shoulder_disp", "hip_disp",
    "active_duration", "curl_time", "return_time", "curl_return_ratio",
    "vel_peak", "vel_mean_abs", "curl_vel_mean", "return_vel_mean", "accel_rms",
]


def angle_deg(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Angle at vertex b formed by a-b-c, in degrees. Works on (..., 2) arrays."""
    v1, v2 = a - b, c - b
    denom = np.linalg.norm(v1, axis=-1) * np.linalg.norm(v2, axis=-1)
    cos = np.sum(v1 * v2, axis=-1) / np.maximum(denom, 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


def smooth(x: np.ndarray, k: int) -> np.ndarray:
    if k <= 1 or len(x) < 3:
        return np.asarray(x, dtype=float)
    k = min(k, len(x) if len(x) % 2 else len(x) - 1)
    pad = k // 2
    xp = np.pad(np.asarray(x, dtype=float), pad, mode="edge")
    return np.convolve(xp, np.ones(k) / k, mode="valid")


def elbow_angle(kp: np.ndarray) -> np.ndarray:
    """Elbow angle for keypoints (..., 4, 2)."""
    return angle_deg(kp[..., SH, :], kp[..., EL, :], kp[..., WR, :])


def frame_metrics(kp: np.ndarray) -> dict[str, np.ndarray]:
    """Per-frame geometric quantities for keypoints (T, 4, 2)."""
    s, e, w, h = kp[:, SH], kp[:, EL], kp[:, WR], kp[:, HP]
    torso = h - s
    length = np.maximum(np.linalg.norm(torso, axis=-1), 1e-6)
    axis = torso / length[:, None]                       # unit vector shoulder -> hip
    perp = np.stack([-axis[:, 1], axis[:, 0]], axis=-1)  # unit vector perpendicular to the torso
    rel_e, rel_w = e - s, w - s
    return {
        "torso_len": length,
        "elbow_angle": angle_deg(s, e, w),
        "shoulder_angle": angle_deg(h, s, e),
        "torso_angle": np.degrees(np.arctan2(axis[:, 0], axis[:, 1])),  # 0 = upright
        "elbow_along": np.sum(rel_e * axis, -1) / length,
        "elbow_perp": np.sum(rel_e * perp, -1) / length,
        "wrist_along": np.sum(rel_w * axis, -1) / length,
        "wrist_perp": np.sum(rel_w * perp, -1) / length,
    }


def _ptp(x) -> float:
    return float(np.max(x) - np.min(x))


def window_features(kp: np.ndarray, t: np.ndarray, smoothing_window: int = 5) -> np.ndarray:
    """Feature vector (ordered as FEATURE_NAMES) for one movement window / repetition."""
    kp = np.asarray(kp, dtype=float)
    t = np.asarray(t, dtype=float)
    if kp.ndim != 3 or kp.shape[1:] != (4, 2) or len(t) != len(kp):
        raise ValueError("kp must be (T,4,2) and t must be (T,)")
    if len(t) < 5:
        raise ValueError("need at least 5 frames to compute features")
    t = t + np.arange(len(t)) * 1e-6  # strictly increasing
    m = frame_metrics(kp)
    k = smoothing_window
    ang = smooth(m["elbow_angle"], k)
    sh_ang = smooth(m["shoulder_angle"], k)
    torso_ang = smooth(m["torso_angle"], k)
    e_perp, e_along = smooth(m["elbow_perp"], k), smooth(m["elbow_along"], k)
    w_along, w_perp = smooth(m["wrist_along"], k), smooth(m["wrist_perp"], k)
    L = float(np.median(m["torso_len"]))
    sh_x, sh_y = smooth(kp[:, SH, 0], k), smooth(kp[:, SH, 1], k)
    hp_x, hp_y = smooth(kp[:, HP, 0], k), smooth(kp[:, HP, 1], k)

    a_min, a_max = float(ang.min()), float(ang.max())
    rng = a_max - a_min
    # active segment = while the elbow is noticeably flexed relative to its extended position
    thr = a_max - 0.1 * rng
    below = np.where(ang < thr)[0]
    i0, i1 = (int(below[0]), int(min(below[-1] + 1, len(ang) - 1))) if len(below) else (0, len(ang) - 1)
    i_min = int(np.argmin(ang))
    curl_time = max(t[i_min] - t[i0], 1e-3)
    return_time = max(t[i1] - t[i_min], 1e-3)
    vel = np.gradient(ang, t)
    acc = np.gradient(vel, t)
    vseg = vel[i0:i1 + 1] if i1 > i0 else vel
    aseg = acc[i0:i1 + 1] if i1 > i0 else acc
    curl_v = vel[i0:i_min + 1] if i_min > i0 else vel[:1]
    ret_v = vel[i_min:i1 + 1] if i1 > i_min else vel[-1:]

    f = {
        "elbow_angle_min": a_min,
        "elbow_angle_max": a_max,
        "elbow_angle_range": rng,
        "elbow_angle_start": float(np.mean(ang[:3])),
        "elbow_angle_end": float(np.mean(ang[-3:])),
        "shoulder_angle_max": float(sh_ang.max()),
        "shoulder_angle_range": _ptp(sh_ang),
        "torso_angle_range": _ptp(torso_ang),
        "torso_angle_maxdev": float(np.max(np.abs(torso_ang - np.median(torso_ang)))),
        "elbow_perp_range": _ptp(e_perp),
        "elbow_perp_maxdev": float(np.max(np.abs(e_perp - np.mean(e_perp[:3])))),
        "elbow_along_range": _ptp(e_along),
        "wrist_along_min": float(w_along.min()),
        "wrist_perp_range": _ptp(w_perp),
        "shoulder_disp_x": _ptp(sh_x) / L,
        "shoulder_disp_y": _ptp(sh_y) / L,
        "shoulder_disp": float(np.hypot(_ptp(sh_x), _ptp(sh_y)) / L),
        "hip_disp": float(np.hypot(_ptp(hp_x), _ptp(hp_y)) / L),
        "active_duration": float(t[i1] - t[i0]),
        "curl_time": float(curl_time),
        "return_time": float(return_time),
        "curl_return_ratio": float(curl_time / return_time),
        "vel_peak": float(np.percentile(np.abs(vseg), 95)),
        "vel_mean_abs": float(np.mean(np.abs(vseg))),
        "curl_vel_mean": float(np.mean(np.abs(curl_v))),
        "return_vel_mean": float(np.mean(np.abs(ret_v))),
        "accel_rms": float(np.sqrt(np.mean(aseg ** 2))),
    }
    return np.array([f[n] for n in FEATURE_NAMES], dtype=float)


def features_to_dict(vec: np.ndarray) -> dict[str, float]:
    return {n: float(v) for n, v in zip(FEATURE_NAMES, vec)}
