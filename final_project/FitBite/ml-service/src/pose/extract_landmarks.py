"""CLI: extract per-frame landmarks from videos into .npz files (data/landmarks).

    python -m src.pose.extract_landmarks --videos data/raw --out data/landmarks

Each npz contains t (seconds), xy (T,33,2), vis (T,33), aspect. Frames without a
detected person get visibility 0 so downstream validation rejects them.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from src.config import load_config
from src.pose.estimator import create_estimator
from src.pose.landmarks import NUM_LANDMARKS

VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


def extract_video(path: Path, cfg: dict) -> dict:
    import cv2

    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    est = create_estimator(cfg["pose"])
    ts, xys, viss, aspect, i = [], [], [], 1.0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t_ms = cap.get(cv2.CAP_PROP_POS_MSEC) or (i * 1000.0 / fps)
        pose = est.estimate(frame, int(t_ms))
        aspect = frame.shape[1] / float(frame.shape[0])
        ts.append(t_ms / 1000.0)
        xys.append(pose.xy if pose is not None else np.zeros((NUM_LANDMARKS, 2)))
        viss.append(pose.visibility if pose is not None else np.zeros(NUM_LANDMARKS))
        i += 1
    cap.release()
    est.close()
    return {"t": np.array(ts), "xy": np.array(xys, dtype=np.float32), "vis": np.array(viss, dtype=np.float32),
            "aspect": np.float32(aspect)}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", default="data/raw")
    ap.add_argument("--out", default="data/landmarks")
    ap.add_argument("--config", default=None)
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    vids = [p for p in sorted(Path(a.videos).rglob("*")) if p.suffix.lower() in VIDEO_EXT]
    for p in vids:
        print(f"extracting {p.name} ...")
        np.savez_compressed(out / f"{p.stem}.npz", **extract_video(p, cfg))
    print(f"done: {len(vids)} videos -> {out}")


if __name__ == "__main__":
    main()
