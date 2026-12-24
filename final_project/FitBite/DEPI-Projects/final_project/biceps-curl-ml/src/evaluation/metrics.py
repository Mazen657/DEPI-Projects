from __future__ import annotations

import numpy as np
from sklearn.metrics import multilabel_confusion_matrix, precision_recall_fscore_support


def multilabel_report(Y_true: np.ndarray, Y_pred: np.ndarray, classes: list[str]) -> dict:
    p, r, f, s = precision_recall_fscore_support(Y_true, Y_pred, average=None, zero_division=0)
    cms = multilabel_confusion_matrix(Y_true, Y_pred)
    per = {c: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i]),
               "confusion_matrix": {"tn": int(cms[i][0, 0]), "fp": int(cms[i][0, 1]), "fn": int(cms[i][1, 0]), "tp": int(cms[i][1, 1])}}
           for i, c in enumerate(classes)}
    correct_true = Y_true.sum(1) == 0
    return {"per_class": per, "macro_f1": float(np.mean(f)), "macro_precision": float(np.mean(p)), "macro_recall": float(np.mean(r)),
            "exact_match": float(np.mean((Y_true == Y_pred).all(1))), "n": int(len(Y_true)),
            # share of truly-correct reps for which any error was reported ("false feedback")
            "false_feedback_rate": float(np.mean(Y_pred[correct_true].sum(1) > 0)) if correct_true.any() else None}


def best_thresholds(Y_true: np.ndarray, P: np.ndarray, classes: list[str], grid=np.arange(0.3, 0.71, 0.05)) -> dict[str, float]:
    out = {}
    for i, c in enumerate(classes):
        if Y_true[:, i].sum() == 0:
            out[c] = 0.5
            continue
        scores = []
        for th in grid:
            pr = (P[:, i] >= th).astype(int)
            tp = int(((pr == 1) & (Y_true[:, i] == 1)).sum()); fp = int(((pr == 1) & (Y_true[:, i] == 0)).sum()); fn = int(((pr == 0) & (Y_true[:, i] == 1)).sum())
            scores.append(2 * tp / max(2 * tp + fp + fn, 1))
        # prefer the threshold closest to 0.5 among the best ones (stable, less overfit to validation)
        best = max(scores)
        cands = [g for g, s in zip(grid, scores) if s >= best - 1e-9]
        out[c] = float(min(cands, key=lambda g: abs(g - 0.5)))
    return out


def rep_count_accuracy(gt_counts: list[int], pred_counts: list[int]) -> dict:
    g, p = np.asarray(gt_counts, float), np.asarray(pred_counts, float)
    return {"exact_match_videos": float(np.mean(g == p)), "mean_abs_error": float(np.mean(np.abs(g - p))),
            "total_gt": int(g.sum()), "total_pred": int(p.sum()), "count_accuracy": float(1 - np.abs(g - p).sum() / max(g.sum(), 1))}
