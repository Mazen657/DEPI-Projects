"""Content-based day-plan recommender.

Hand-written rules decide which food categories make up a meal; a bounded least-squares
fit chooses the grams; two small unsupervised models (nearest neighbours, k-means) on
food composition support swaps, preferences and variety. No user behaviour data is used.
"""
import re
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear
from sklearn.cluster import KMeans
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

import nutrifit

MEAL_SHARES = {"breakfast": 0.25, "lunch": 0.35, "dinner": 0.30, "snacks": 0.10}
TARGET_KEYS = ("kcal", "protein_g", "fat_g", "carbs_g")
FIT_WEIGHTS = np.array([2.0, 2.5, 1.0, 1.0])  # calories and protein matter most
N_CLUSTERS = 8

# role -> (allowlist groups, meal letter): B breakfast, L lunch and dinner, S snacks.
# "protein" covers meat, fish, eggs, legumes, cheese and yoghurt.
POOLS = {
    "b_protein": (["protein"], "B"), "b_carb": (["carb"], "B"), "b_vegetable": (["vegetable"], "B"),
    "b_fruit": (["fruit"], "B"),
    "protein": (["protein"], "L"), "carb": (["carb"], "L"), "vegetable": (["vegetable"], "L"),
    "extra": (["extra"], "L"),
    "snack_dairy": (["milk", "protein"], "S"), "s_fruit": (["fruit"], "S"), "nuts": (["extra"], "S"),
}
# Each meal has 2-4 components. Gram limits per food are in data/portion_bounds.csv.
_MAIN = ["protein", "carb", "vegetable", "extra"]
TEMPLATES = {
    "breakfast": ["b_protein", "b_carb", "b_vegetable", "b_fruit"],
    "lunch": _MAIN,
    "dinner": _MAIN,
    "snacks": ["snack_dairy", "s_fruit", "nuts"],
}
OPTIONAL = {"b_fruit", "extra"}  # the search tries meals both with and without these
# Roles that may be left out when exclusions empty them; the meal still has 2 or more components.
SKIPPABLE = {"b_fruit", "extra", "snack_dairy", "nuts"}
TOLERANCE_PCT = 10

MEAT_TERMS = ["liver", "duck", "rabbit", "pork", "beef", "chicken", "turkey", "ham", "bacon", "sausage", "meat", "lamb", "veal",
              "fish", "shellfish", "shrimp", "salmon", "tuna", "crab", "gelatin", "lard",
              "pepperoni", "salami", "frankfurter", "anchovy"]
PORK_TERMS = ["pork", "ham", "bacon", "pepperoni", "salami", "lard", "sausage", "frankfurter",
              "bologna", "prosciutto", "chorizo", "gelatin"]


@lru_cache(maxsize=1)
def _catalog() -> pd.DataFrame:
    meta = pd.read_csv(nutrifit.DATA / "food_meta.csv")
    table = nutrifit.load_foods().merge(meta, on="fdc_id", validate="one_to_one")
    table["cluster"] = -1
    usable = table["kcal"] > 0
    model = KMeans(n_clusters=N_CLUSTERS, n_init=10, random_state=0)
    table.loc[usable, "cluster"] = model.fit_predict(features(table[usable]))
    allowed = pd.read_csv(nutrifit.DATA.parent / "allowlist.csv", encoding="utf-8")
    unknown = set(allowed["fdc_id"]) - set(table["fdc_id"])
    if unknown:
        raise ValueError(f"allowlist.csv has ids that are not in the food table: {sorted(unknown)}")
    table = table.merge(allowed[["fdc_id", "name_ar", "group", "meals"]], on="fdc_id", how="left")
    bounds = pd.read_csv(nutrifit.DATA.parent / "portion_bounds.csv")
    unbounded = set(allowed["fdc_id"]) - set(bounds["fdc_id"])
    if unbounded:
        raise ValueError(f"Allowlisted foods without portion limits (run portions.py): {sorted(unbounded)}")
    table = table.merge(bounds[["fdc_id", "min_g", "max_g"]], on="fdc_id", how="left")
    return table.set_index("fdc_id", drop=False)


def features(table: pd.DataFrame) -> np.ndarray:
    """Standardised composition: energy share of protein/fat/carbs, energy density, fibre."""
    energy = np.column_stack([4 * table["protein_g"], 9 * table["fat_g"], 4 * table["carbs_g"]])
    shares = energy / np.maximum(energy.sum(axis=1, keepdims=True), 1e-9)
    extra = np.column_stack([np.log1p(table["kcal"]), np.log1p(table["fiber_g"].fillna(0))])
    return StandardScaler().fit_transform(np.hstack([shares, extra]))


@lru_cache(maxsize=1)
def _neighbour_index():
    table = _catalog()
    table = table[table["kcal"] > 0]
    matrix = features(table)
    return table, matrix, NearestNeighbors().fit(matrix)


def similar_foods(fdc_id: int, n: int = 5, same_category: bool = True, exclude_terms=(),
                  vegetarian: bool = False, no_pork: bool = False) -> pd.DataFrame:
    """Swap ideas: suitable foods with the most similar composition (not similar taste).

    Pass the same exclusions as to plan_day, otherwise swaps can contain excluded foods.
    """
    table, matrix, index = _neighbour_index()
    if fdc_id not in table.index:
        raise KeyError(f"Unknown or zero-calorie fdc_id: {fdc_id}")
    position = table.index.get_loc(fdc_id)
    _, order = index.kneighbors(matrix[position:position + 1], n_neighbors=len(table))
    found = table.iloc[order[0]]
    found = found[(found["fdc_id"] != fdc_id) & _allowed(found, exclude_terms, vegetarian, no_pork)]
    if same_category:
        found = found[found["category_id"] == table.at[fdc_id, "category_id"]]
    columns = ["fdc_id", "description", *TARGET_KEYS, "category"]
    return found.head(n)[columns].reset_index(drop=True)


def _term_pattern(terms):
    return r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")(?:s|es)?\b"


def _allowed(table: pd.DataFrame, exclude_terms, vegetarian, no_pork) -> pd.Series:
    """Which foods may be suggested, given the suitability rules and the person's exclusions."""
    if isinstance(exclude_terms, str):
        raise TypeError("exclude_terms must be a list of words, not a string")
    banned = list(exclude_terms)
    if vegetarian:
        banned += MEAT_TERMS
    if no_pork:
        banned += PORK_TERMS
    allowed = table["group"].notna()  # only curated foods are ever suggested
    if banned:
        text = table["description"] + " | " + table["ingredients"].fillna("")
        allowed &= ~text.str.contains(_term_pattern(banned), case=False, regex=True)
    return allowed


@lru_cache(maxsize=32)
def _pools(exclude_terms: tuple, vegetarian: bool, no_pork: bool) -> dict:
    table = _catalog()
    table = table[_allowed(table, exclude_terms, vegetarian, no_pork)]
    return {name: table[table["group"].isin(groups) & table["meals"].str.contains(meal, na=False)]
            for name, (groups, meal) in POOLS.items()}


@lru_cache(maxsize=1)
def _arrays() -> dict:
    """fdc_id -> (macros per gram, default g, cluster, min g, max g); keeps pandas out of the search loop."""
    table = _catalog()
    macros = table[list(TARGET_KEYS)].to_numpy(float) / 100
    columns = (macros, table["default_g"].to_numpy(float), table["cluster"],
               table["min_g"].to_numpy(float), table["max_g"].to_numpy(float))
    return dict(zip(table.index, zip(*columns)))


def _fit(ids, goal_vector: np.ndarray, scale_by=None):
    """Choose grams, strictly inside each food's limits, that bring the meal closest to the goal."""
    arrays = _arrays()
    per_gram = np.array([arrays[i][0] for i in ids]).T
    low = np.array([arrays[i][3] for i in ids])
    high = np.array([arrays[i][4] for i in ids])
    default = np.clip(np.nan_to_num([arrays[i][1] for i in ids], nan=100.0), low, high)
    scale = FIT_WEIGHTS / np.maximum(goal_vector if scale_by is None else scale_by, 1.0)
    pull = 0.08 / default  # gentle preference for the USDA default portion
    matrix = np.vstack([per_gram * scale[:, None], np.diag(pull)])
    wanted = np.concatenate([goal_vector * scale, pull * default])
    grams = lsq_linear(matrix, wanted, bounds=(low, high), method="bvls").x
    grams = np.clip(5 * np.round(grams / 5), low, high)
    cost = float(np.sum(((per_gram @ grams - goal_vector) * scale) ** 2))
    cost += 0.05 * float(np.mean(((grams - default) / default) ** 2))
    return grams, cost


def reachable_range(pools: dict, templates: dict) -> dict:
    """Lowest and highest daily total the limits allow, one nutrient at a time.

    A target outside this range is impossible. One inside it may still be unreachable
    together with the other targets.
    """
    arrays = _arrays()
    low, high = np.zeros(4), np.zeros(4)
    for roles in templates.values():
        for role in roles:
            ids = pools[role].index
            if not len(ids):
                continue
            if role not in OPTIONAL:
                low += np.min([arrays[i][0] * arrays[i][3] for i in ids], axis=0)
            high += np.max([arrays[i][0] * arrays[i][4] for i in ids], axis=0)
    return {k: (float(a), float(b)) for k, a, b in zip(TARGET_KEYS, low, high)}


def find_gaps(totals: dict, targets: dict, reach: dict) -> list:
    """Every target missed by more than the tolerance, with the size of the miss."""
    gaps = []
    for key in TARGET_KEYS:
        gap = totals[key] - targets[key]
        if abs(gap) <= targets[key] * TOLERANCE_PCT / 100:
            continue
        low, high = reach[key]
        impossible = targets[key] * 0.9 > high or targets[key] * 1.1 < low
        gaps.append({"nutrient": key, "target": round(targets[key], 1), "planned": totals[key],
                     "gap": round(gap, 1), "gap_pct": round(100 * gap / targets[key], 1),
                     "reason": "outside what the portion limits allow" if impossible
                     else "not met by any combination the search tried"})
    return gaps


def _plan_meal(name, goal_vector, pools, rng, used, liked, n_candidates, cluster_penalty,
               templates, skippable):
    roles = [r for r in templates[name] if len(pools[r])]
    missing = [r for r in templates[name] if not len(pools[r]) and r not in skippable]
    if missing:
        raise ValueError(f"Exclusions leave no food for {name}: {missing}")
    best = None
    for _ in range(n_candidates):
        # Pick a category first, then a food, so large categories do not dominate.
        picks = []
        for role in roles:
            if role in OPTIONAL and rng.random() < 0.5:
                continue
            pool = pools[role]
            category = rng.choice(np.sort(pool["category_id"].unique()))  # WWEIA category
            ids = pool.index[pool["category_id"] == category]
            picks.append(int(ids[rng.integers(len(ids))]))
        if len(set(picks)) < len(picks):
            continue
        grams, cost = _fit(picks, goal_vector)
        kept = [i for i, g in zip(picks, grams) if g > 0]
        cost += 2.0 * sum(i in used["foods"] for i in kept)
        cost += cluster_penalty * sum(used["clusters"].count(_arrays()[i][2]) for i in kept)
        cost -= 0.15 * sum(i in liked for i in kept)
        if best is None or cost < best[0]:
            best = (cost, picks, grams)

    _, picks, grams = best
    foods = _catalog().loc[picks]
    items = []
    for (_, food), g in zip(foods.iterrows(), grams):
        if g <= 0:
            continue
        item = {"fdc_id": int(food["fdc_id"]), "description": food["description"],
                "name_ar": food["name_ar"], "grams": int(g)}
        item.update({k: round(float(food[k]) * g / 100, 1) for k in TARGET_KEYS})
        items.append(item)
        used["foods"].add(item["fdc_id"])
        used["clusters"].append(int(food["cluster"]))
    totals = nutrifit.meal_total([(i["fdc_id"], i["grams"]) for i in items])
    return {"items": items, "totals": {k: round(totals[k], 1) for k in TARGET_KEYS},
            "target": {k: round(float(v), 1) for k, v in zip(TARGET_KEYS, goal_vector)}}


def plan_day(targets: dict, seed: int = 0, recent_ids=(), liked_ids=(), exclude_terms=(),
             vegetarian: bool = False, no_pork: bool = False, n_candidates: int = 120,
             cluster_penalty: float = 0.02, *, pools=None, templates=TEMPLATES,
             skippable=SKIPPABLE) -> dict:
    """Plan breakfast, lunch, dinner and snacks for targets from nutrifit.daily_targets().

    recent_ids: foods to avoid (pass the last few days' picks for variety).
    liked_ids: foods the user says they like; they and their nearest neighbours get a bonus.
    exclude_terms: words matched against food and ingredient names. NOT an allergy filter.
    """
    if isinstance(exclude_terms, str):
        raise TypeError("exclude_terms must be a list of words, not a string")
    if n_candidates < 1:
        raise ValueError("n_candidates must be at least 1")
    rng = np.random.default_rng(seed)
    if pools is None:
        pools = _pools(tuple(exclude_terms), vegetarian, no_pork)
    liked = set()
    for fdc_id in liked_ids:
        liked |= {fdc_id, *similar_foods(fdc_id, n=5)["fdc_id"]}
    used = {"foods": set(recent_ids), "clusters": []}
    day = np.array([targets[k] for k in TARGET_KEYS], float)

    meals = {name: _plan_meal(name, day * share, pools, rng, used, liked, n_candidates, cluster_penalty,
                              templates, skippable)
             for name, share in MEAL_SHARES.items()}
    totals = {k: round(sum(m["totals"][k] for m in meals.values()), 1) for k in TARGET_KEYS}
    error = {k: round(100 * (totals[k] - targets[k]) / targets[k], 1) for k in TARGET_KEYS}
    return {"meals": meals, "totals": totals, "target": {k: round(targets[k], 1) for k in TARGET_KEYS},
            "error_pct": error,
            "gaps": find_gaps(totals, targets, reachable_range(pools, templates)),
            "within_tolerance": abs(error["kcal"]) <= 10 and abs(error["protein_g"]) <= 10,
            "disclaimer": "Estimates only, not medical or dietary advice."}


def plan_days(targets: dict, days: int = 7, seed: int = 0, memory: int = 2, **options) -> list:
    """Several days, avoiding foods used in the previous `memory` days."""
    plans, history = [], []
    for day in range(days):
        recent = [i for ids in history[-memory:] for i in ids] if memory else []
        plan = plan_day(targets, seed=seed + day, recent_ids=recent, **options)
        plans.append(plan)
        history.append([i["fdc_id"] for m in plan["meals"].values() for i in m["items"]])
    return plans
