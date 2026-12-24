"""Latency benchmark.

    python -m src.evaluation.benchmark                    # feature + inference path on synthetic landmarks
    python -m src.evaluation.benchmark --video clip.mp4   # full path incl. MediaPipe pose on a real video
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np

from src.config import load_config
from src.pipeline import AnalysisPipeline
from src.pose.landmarks import PoseFrame
from src.training.synthetic import generate_session, make_subject


def bench_landmarks(cfg, reps=40, seed=0) -> dict:
    rng = np.random.default_rng(seed)
    s = generate_session(rng, make_subject(rng, 0), reps, fps=15)
    pipe = AnalysisPipeline(cfg)
    for i in range(len(s["t"])):
        pipe.process_pose(PoseFrame(s["xy"][i], s["vis"][i], s["aspect"]), float(s["t"][i]))
    return {"frames": len(s["t"]), "reps": pipe.rep_count, **pipe.latency.stats()}


def bench_video(cfg, path) -> dict:
    import cv2

    from src.pose.estimator import create_estimator
    est, pipe, cap = create_estimator(cfg["pose"]), AnalysisPipeline(cfg), cv2.VideoCapture(path)
    pose_ms, total, n = [], [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t0 = time.perf_counter()
        pose = est.estimate(frame, int(cap.get(cv2.CAP_PROP_POS_MSEC)))
        t1 = time.perf_counter()
        pipe.process_pose(pose, cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0 + n * 1e-6)
        total.append((time.perf_counter() - t0) * 1000); pose_ms.append((t1 - t0) * 1000); n += 1
    a = np.array(total)
    return {"frames": n, "reps": pipe.rep_count, "pose_mean_ms": float(np.mean(pose_ms)), "total_mean_ms": float(a.mean()),
            "total_p95_ms": float(np.percentile(a, 95)), "processing_fps": float(1000 / a.mean())}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=None)
    a = ap.parse_args(argv)
    cfg = load_config()
    out = bench_video(cfg, a.video) if a.video else bench_landmarks(cfg)
    out["target_ms"] = cfg["performance"]["max_latency_ms"]
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
