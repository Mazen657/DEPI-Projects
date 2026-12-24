"""End-to-end evaluation on held-out (test) subjects through the production pipeline.

    python -m src.evaluation.evaluate --data-dir data --split test
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from src.config import load_config, resolve_path
from src.evaluation.metrics import multilabel_report, rep_count_accuracy
from src.inference.model import load_classifier
from src.pipeline import AnalysisPipeline
from src.pose.landmarks import PoseFrame
from src.training.dataset import load_annotations, load_landmarks, match_reps


def evaluate(data_dir="data", split="test", cfg=None, model_path=None) -> dict:
    cfg = cfg or load_config()
    clf = load_classifier(cfg, model_path)
    classes = cfg["classes"]
    split_file = resolve_path(cfg["model"]["path"]).with_name("split.json")
    subjects = set(json.loads(split_file.read_text())[split]) if split_file.exists() else None
    ann = load_annotations(Path(data_dir) / "annotations" / "annotations.jsonl")
    by_video = defaultdict(list)
    for r in ann:
        if subjects is None or r["subject_id"] in subjects:
            by_video[r["video_id"]].append(r)
    gt_counts, pred_counts, Yt, Yp, correct_scores, subj_scores = [], [], [], [], [], defaultdict(list)
    lat = []
    for vid, rows in by_video.items():
        lm = load_landmarks(Path(data_dir) / "landmarks" / rows[0].get("landmarks", f"{vid}.npz"))
        pipe = AnalysisPipeline(cfg, classifier=clf)
        for i in range(len(lm["t"])):
            pipe.process_pose(PoseFrame(lm["xy"][i], lm["vis"][i], lm["aspect"]), float(lm["t"][i]))
        gt_counts.append(len(rows)); pred_counts.append(pipe.rep_count)
        lat.extend(pipe.latency._v)
        for pr, g in match_reps(pipe.reps, rows):
            Yt.append([int(c in g["errors"]) for c in classes])
            Yp.append([int(c in [e["type"] for e in pr.errors]) for c in classes])
            if not g["errors"]:
                subj_scores[g["subject_id"]].append(pr.score)
    Yt, Yp = np.array(Yt), np.array(Yp)
    stds = [np.std(v) for v in subj_scores.values() if len(v) > 2]
    allc = [s for v in subj_scores.values() for s in v]
    lat = np.array(lat)
    return {"split": split, "videos": len(by_video), "rep_counting": rep_count_accuracy(gt_counts, pred_counts),
            "error_detection": multilabel_report(Yt, Yp, classes),
            "score_stability": {"correct_rep_mean_score": float(np.mean(allc)) if allc else None,
                                "mean_within_subject_std": float(np.mean(stds)) if stds else None},
            "latency_ms_feature_inference_only": {"mean": float(lat.mean()), "p95": float(np.percentile(lat, 95))}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--split", default="test", choices=["train", "val", "test"])
    ap.add_argument("--out", default="reports/session_evaluation.json")
    a = ap.parse_args(argv)
    res = evaluate(a.data_dir, a.split)
    p = resolve_path(a.out); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(res, indent=2))
    print(json.dumps({k: res[k] for k in ("rep_counting", "score_stability", "latency_ms_feature_inference_only")}, indent=2))
    print("macro F1:", round(res["error_detection"]["macro_f1"], 3), "| false feedback rate:", res["error_detection"]["false_feedback_rate"])


if __name__ == "__main__":
    main()
