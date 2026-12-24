"""Annotation loading, landmark -> repetition feature table, and subject-wise splitting."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from src.features.extractor import FEATURE_NAMES, FEATURE_VERSION
from src.pipeline import AnalysisPipeline
from src.pose.landmarks import PoseFrame


def load_annotations(path: str | Path) -> list[dict]:
    """JSON-lines (or a JSON list). Required: video_id, subject_id, errors (list). Optional: start/end seconds
    (per-rep boundaries), rep_id, label, camera_view, landmarks (npz file name)."""
    text = Path(path).read_text(encoding="utf-8").strip()
    rows = json.loads(text) if text.startswith("[") else [json.loads(l) for l in text.splitlines() if l.strip()]
    for r in rows:
        for k in ("video_id", "subject_id"):
            if k not in r:
                raise ValueError(f"annotation missing '{k}': {r}")
        r.setdefault("errors", [] if r.get("label", "correct") == "correct" else [r["label"]])
    return rows


def dataset_version(path: str | Path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()[:10]


def load_landmarks(path: str | Path) -> dict:
    z = np.load(path)
    return {"t": z["t"], "xy": z["xy"], "vis": z["vis"], "aspect": float(z["aspect"])}


def extract_reps(lm: dict, cfg: dict) -> list:
    """Run the *production* pipeline (without ML) over stored landmarks -> detected RepResults."""
    pipe = AnalysisPipeline(cfg, run_inference=False)
    t0 = float(lm["t"][0])
    for i in range(len(lm["t"])):
        pose = PoseFrame(lm["xy"][i], lm["vis"][i], lm["aspect"])
        pipe.process_pose(pose, float(lm["t"][i]) - t0)
    return pipe.reps, t0


def iou(a0, a1, b0, b1) -> float:
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    union = (a1 - a0) + (b1 - b0) - inter
    return inter / union if union > 0 else 0.0


def match_reps(pred_reps, gt_rows, t0: float = 0.0, min_iou: float = 0.3) -> list[tuple]:
    """Greedy IoU matching of detected reps to annotated reps. Returns [(pred_rep, gt_row)]."""
    pairs, used = [], set()
    for pr in pred_reps:
        best, best_i = None, min_iou
        for j, g in enumerate(gt_rows):
            if j in used:
                continue
            v = iou(pr.start_t + t0, pr.end_t + t0, g["start"], g["end"])
            if v >= best_i:
                best, best_i = j, v
        if best is not None:
            used.add(best)
            pairs.append((pr, gt_rows[best]))
    return pairs


def build_feature_table(annotations: list[dict], data_dir: str | Path, cfg: dict) -> dict:
    classes = cfg["classes"]
    by_video = defaultdict(list)
    for r in annotations:
        by_video[r["video_id"]].append(r)
    X, Y, subj, vids, rids = [], [], [], [], []
    stats = {"videos": 0, "annotated_reps": 0, "detected_reps": 0, "matched_reps": 0}
    lm_dir = Path(data_dir) / "landmarks"
    for vid, rows in by_video.items():
        path = lm_dir / rows[0].get("landmarks", f"{vid}.npz")
        if not path.exists():
            continue
        lm = load_landmarks(path)
        reps, t0 = extract_reps(lm, cfg)
        stats["videos"] += 1
        stats["annotated_reps"] += len(rows)
        stats["detected_reps"] += len(reps)
        if all(r.get("start") is not None and r.get("end") is not None for r in rows):
            pairs = match_reps(reps, rows, t0=t0)
        else:   # video-level label: applies to every detected rep
            pairs = [(rep, rows[0]) for rep in reps]
        for rep, g in pairs:
            X.append(rep.features)
            Y.append([1 if c in g["errors"] else 0 for c in classes])
            subj.append(g["subject_id"]); vids.append(vid); rids.append(g.get("rep_id", rep.rep_id))
        stats["matched_reps"] += len(pairs)
    return {"X": np.array(X), "Y": np.array(Y, dtype=int), "subjects": np.array(subj), "videos": np.array(vids),
            "rep_ids": np.array(rids), "classes": classes, "feature_names": FEATURE_NAMES,
            "feature_version": FEATURE_VERSION, "stats": stats}


def subject_split(subjects: np.ndarray, seed: int = 42, fractions=(0.70, 0.15, 0.15)) -> dict[str, list[str]]:
    """Split by subject (never by frame/rep): no subject appears in two partitions."""
    ids = sorted(set(subjects.tolist()))
    rng = np.random.default_rng(seed)
    rng.shuffle(ids)
    n = len(ids)
    n_tr, n_va = int(round(n * fractions[0])), int(round(n * fractions[1]))
    split = {"train": ids[:n_tr], "val": ids[n_tr:n_tr + n_va], "test": ids[n_tr + n_va:]}
    assert not (set(split["train"]) & set(split["test"])) and not (set(split["val"]) & set(split["test"]))
    return split
