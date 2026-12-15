"""Measure the planner and the two unsupervised models. Writes reports/evaluation.json.

The body profiles below are a grid of test INPUTS, not user data. No result here says
anything about whether real people would like, or benefit from, the suggestions.
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score, silhouette_score

import nutrifit
import recommender as rec

PROFILES = [
    dict(sex=sex, weight_kg=w, height_cm=h, age=age, activity=a, goal=g)
    for sex, (w, h, age), a, g in itertools.product(
        ["male", "female"], [(52, 160, 22), (72, 170, 40), (105, 180, 55)],
        ["sedentary", "moderate", "very_active"], ["lose", "maintain", "gain"])
]


def accuracy(**options):
    plans = [rec.plan_day(nutrifit.daily_targets(**p), seed=i, **options) for i, p in enumerate(PROFILES)]
    out = {"plans": len(plans), "share_within_10pct_kcal_and_protein": np.mean([p["within_tolerance"] for p in plans])}
    for key in rec.TARGET_KEYS:
        errors = np.abs([p["error_pct"][key] for p in plans])
        out[key] = {"median_abs_error_pct": np.median(errors), "p95": np.percentile(errors, 95), "max": errors.max()}
    meal_errors = [abs(m["totals"]["kcal"] / m["target"]["kcal"] - 1) * 100 for p in plans for m in p["meals"].values()]
    out["meal_kcal_abs_error_pct"] = {"median": np.median(meal_errors), "p95": np.percentile(meal_errors, 95)}
    return out


def variety(**options):
    """Over 7 days: share of picks that are distinct foods, and distinct clusters per day."""
    catalog = rec._catalog()
    unique, clusters, within = [], [], []
    for i, profile in enumerate(PROFILES[::4]):
        plans = rec.plan_days(nutrifit.daily_targets(**profile), seed=100 * i, **options)
        days = [[x["fdc_id"] for m in p["meals"].values() for x in m["items"]] for p in plans]
        flat = sum(days, [])
        unique.append(len(set(flat)) / len(flat))
        clusters += [len(set(catalog.loc[d, "cluster"])) / len(d) for d in days]
        within += [p["within_tolerance"] for p in plans]
    return {"distinct_food_share": np.mean(unique), "distinct_cluster_per_item": np.mean(clusters),
            "share_within_tolerance": np.mean(within)}


def clustering():
    table = rec._catalog()
    table = table[table["kcal"] > 0]
    matrix = rec.features(table)
    silhouette = {}
    for k in range(4, 13):
        labels = KMeans(k, n_init=10, random_state=0).fit_predict(matrix)
        silhouette[k] = silhouette_score(matrix, labels)
    runs = [KMeans(rec.N_CLUSTERS, n_init=10, random_state=s).fit_predict(matrix) for s in range(5)]
    return {"rows": len(table), "k_used": rec.N_CLUSTERS, "silhouette_by_k": silhouette,
            "seed_stability_ARI_min": min(adjusted_rand_score(runs[0], r) for r in runs[1:]),
            "NMI_with_WWEIA_category": normalized_mutual_info_score(table["category_id"], runs[0])}


def neighbours(k=10):
    table, matrix, index = rec._neighbour_index()
    _, order = index.kneighbors(matrix, n_neighbors=k + 1)
    category = table["category_id"].to_numpy()
    agree = np.mean([np.mean(category[row[row != i][:k]] == category[i]) for i, row in enumerate(order)])
    share = table["category_id"].value_counts(normalize=True)
    return {"same_category_share_at_10": agree, "chance": float((share ** 2).sum())}


SECTIONS = {
    "planner": lambda: accuracy(),
    "baseline_one_random_combination": lambda: accuracy(n_candidates=1),
    "vegetarian": lambda: accuracy(vegetarian=True),
    "no_pork": lambda: accuracy(no_pork=True),
    "variety_full": lambda: variety(),
    "variety_no_cluster_penalty": lambda: variety(cluster_penalty=0.0),
    "variety_no_memory": lambda: variety(memory=0),
    "clustering": clustering,
    "nearest_neighbours": neighbours,
}


def main(names):
    """Run the named sections (default: all), saving after each one."""
    path = Path(__file__).resolve().parent / "reports" / "evaluation.json"
    path.parent.mkdir(exist_ok=True)
    report = json.loads(path.read_text()) if names and path.exists() else {}
    for name in names or SECTIONS:
        report[name] = SECTIONS[name]()
        path.write_text(json.dumps(report, indent=2, default=lambda v: v.item()))
        print(name, json.dumps(report[name], default=lambda v: v.item()), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
