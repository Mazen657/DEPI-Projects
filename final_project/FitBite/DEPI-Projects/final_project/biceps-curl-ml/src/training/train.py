"""Train + evaluate error classifiers (Random Forest baseline, XGBoost primary).

    python -m src.training.synthetic --out data              # (or extract real landmarks + write annotations)
    python -m src.training.train --data-dir data
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold
from sklearn.multioutput import MultiOutputClassifier

from src.config import load_config, resolve_path
from src.evaluation.metrics import best_thresholds, multilabel_report
from src.inference.model import positive_proba
from src.training.dataset import build_feature_table, dataset_version, load_annotations, subject_split


def make_models(seed: int, xgb_params: dict | None = None) -> dict:
    from xgboost import XGBClassifier

    xp = dict(n_estimators=300, max_depth=4, learning_rate=0.08, subsample=0.9, colsample_bytree=0.9,
              eval_metric="logloss", n_jobs=2, random_state=seed, verbosity=0)
    xp.update(xgb_params or {})
    return {
        "random_forest": (RandomForestClassifier(n_estimators=300, class_weight="balanced_subsample", n_jobs=-1,
                                                 random_state=seed), {"n_estimators": 300, "class_weight": "balanced_subsample"}),
        "xgboost": (MultiOutputClassifier(XGBClassifier(**xp)), xp),
    }


def fit_predict_proba(model, Xtr, Ytr, Xte):
    model.fit(Xtr, Ytr)
    return positive_proba(model, Xte)


def cross_validate(name_models: dict, X, Y, groups, classes, folds=5, seed=42) -> dict:
    """Group-wise (subject) k-fold CV -> out-of-fold macro-F1 per model."""
    out = {}
    k = min(folds, len(set(groups.tolist())))
    for name, (model, _) in name_models.items():
        P = np.zeros(Y.shape, float)
        for tr, te in GroupKFold(n_splits=k).split(X, Y, groups):
            from sklearn.base import clone
            P[te] = fit_predict_proba(clone(model), X[tr], Y[tr], X[te])
        rep = multilabel_report(Y, (P >= 0.5).astype(int), classes)
        out[name] = {"macro_f1": rep["macro_f1"], "per_class_f1": {c: v["f1"] for c, v in rep["per_class"].items()}}
    return out


def tune_xgb(X, Y, groups, seed: int) -> dict:
    grid = [dict(max_depth=d, n_estimators=n, learning_rate=lr) for d in (3, 5) for n in (150, 300) for lr in (0.05, 0.1)]
    best, best_s, results = None, -1, []
    for g in grid:
        m = make_models(seed, g)["xgboost"]
        s = cross_validate({"xgboost": m}, X, Y, groups, ["c"] * Y.shape[1], folds=3, seed=seed)["xgboost"]["macro_f1"]
        results.append({**g, "cv_macro_f1": s})
        if s > best_s:
            best, best_s = g, s
    return {"best": best, "results": results}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--annotations", default=None)
    ap.add_argument("--out", default="models/classifier")
    ap.add_argument("--reports", default="reports")
    ap.add_argument("--config", default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--tune", action="store_true", help="grid-search XGBoost hyper-parameters with subject-wise CV")
    ap.add_argument("--force-model", choices=["random_forest", "xgboost"], default=None)
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    classes = cfg["classes"]
    ann_path = Path(a.annotations or Path(a.data_dir) / "annotations" / "annotations.jsonl")
    ann = load_annotations(ann_path)
    table = build_feature_table(ann, a.data_dir, cfg)
    X, Y, subj = table["X"], table["Y"], table["subjects"]
    print("feature table:", table["stats"], "X", X.shape)
    out_dir, rep_dir = resolve_path(a.out), resolve_path(a.reports)
    out_dir.mkdir(parents=True, exist_ok=True); rep_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(Path(a.data_dir) / "processed" / "features.npz", X=X, Y=Y, subjects=subj,
                        videos=table["videos"], rep_ids=table["rep_ids"], feature_names=np.array(table["feature_names"]))

    split = subject_split(subj, a.seed)
    idx = {k: np.isin(subj, v) for k, v in split.items()}
    Xtr, Ytr, Xva, Yva, Xte, Yte = X[idx["train"]], Y[idx["train"]], X[idx["val"]], Y[idx["val"]], X[idx["test"]], Y[idx["test"]]
    print({k: int(v.sum()) for k, v in idx.items()}, "reps; subjects:", {k: len(v) for k, v in split.items()})

    tuning = None
    xgb_params = None
    if a.tune:
        tuning = tune_xgb(Xtr, Ytr, subj[idx["train"]], a.seed)
        xgb_params = tuning["best"]
        print("tuned xgboost:", xgb_params)
    models = make_models(a.seed, xgb_params)

    cv = cross_validate(models, X[idx["train"] | idx["val"]], Y[idx["train"] | idx["val"]], subj[idx["train"] | idx["val"]], classes, seed=a.seed)
    results = {}
    for name, (model, params) in models.items():
        Pva = fit_predict_proba(model, Xtr, Ytr, Xva)
        th = best_thresholds(Yva, Pva, classes)
        Pte = positive_proba(model, Xte)
        results[name] = {
            "params": {k: (v if isinstance(v, (int, float, str, bool, type(None))) else str(v)) for k, v in params.items()},
            "thresholds": th,
            "validation": multilabel_report(Yva, (Pva >= np.array([th[c] for c in classes])).astype(int), classes),
            "test": multilabel_report(Yte, (Pte >= np.array([th[c] for c in classes])).astype(int), classes),
            "cross_validation": cv[name],
        }
        print(f"{name}: val macro-F1 {results[name]['validation']['macro_f1']:.3f} | test macro-F1 {results[name]['test']['macro_f1']:.3f}")

    rf_v, xg_v = (results[m]["validation"]["macro_f1"] for m in ("random_forest", "xgboost"))
    chosen = a.force_model or ("random_forest" if rf_v >= xg_v - 0.01 else "xgboost")   # prefer the simpler model when equal
    reason = "forced" if a.force_model else ("RF within 0.01 macro-F1 of XGBoost -> simplest model preferred" if chosen == "random_forest" else "XGBoost clearly better on validation")
    model, params = models[chosen]
    imp = None
    if chosen == "random_forest":
        imp = sorted(zip(table["feature_names"], model.feature_importances_.tolist()), key=lambda x: -x[1])
    rf_model = models["random_forest"][0]
    feature_importance = sorted(zip(table["feature_names"], rf_model.feature_importances_.tolist()), key=lambda x: -x[1])

    version = f"{chosen}-{dt.date.today():%Y%m%d}-{dataset_version(ann_path)[:6]}"
    bundle = {"estimator": model, "classes": classes, "feature_names": table["feature_names"], "feature_version": table["feature_version"],
              "thresholds": results[chosen]["thresholds"], "model_type": chosen, "version": version}
    joblib.dump(bundle, out_dir / "model.joblib", compress=3)
    meta = {"model_version": version, "model_type": chosen, "selection_reason": reason, "dataset_version": dataset_version(ann_path),
            "dataset_stats": table["stats"], "synthetic_data": all(r.get("synthetic") for r in ann),
            "feature_version": table["feature_version"], "n_features": len(table["feature_names"]), "classes": classes,
            "split_subjects": {k: len(v) for k, v in split.items()}, "seed": a.seed, "training_params": results[chosen]["params"],
            "thresholds": results[chosen]["thresholds"], "results": {chosen: {k: results[chosen][k] for k in ("validation", "test", "cross_validation")}},
            "library_versions": {"python": platform.python_version(), "scikit-learn": sklearn.__version__},
            "trained_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    (out_dir / "model_metadata.json").write_text(json.dumps(meta, indent=2))
    (out_dir / "split.json").write_text(json.dumps(split, indent=2))
    (rep_dir / "model_comparison.json").write_text(json.dumps({"chosen": chosen, "reason": reason, "models": results,
                                                               "tuning": tuning, "rf_feature_importance": feature_importance}, indent=2))
    print(f"saved {chosen} -> {out_dir/'model.joblib'} ({version}); reason: {reason}")


if __name__ == "__main__":
    main()
