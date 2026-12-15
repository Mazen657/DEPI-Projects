"""Egyptian-style day plans from USDA FNDDS foods. Estimates only.

FNDDS describes foods as eaten in the United States. Each food below is the nearest
entry found there, not an analysis of the Egyptian food.
"""
from itertools import combinations, product

import numpy as np

import nutrifit
import recommender as rec

# role -> exact FNDDS descriptions
FOODS = {
    "breakfast_protein": ["Fava beans, cooked", "Falafel", "Egg, whole, boiled or poached",
                          "Egg, whole, fried with oil"],
    "bread": ["Bread, pita, whole wheat"],  # stand-in for baladi bread
    "white_cheese": ["Cheese, Feta"],  # stand-in for Egyptian white cheese
    "main_protein": ["Fish, tilapia, grilled", "Fish, tilapia, baked or broiled", "Fish, mullet",
                     "Chicken breast, grilled without sauce, skin not eaten",
                     "Chicken leg, drumstick and thigh, baked or broiled, skin not eaten",
                     "Chicken leg, drumstick and thigh, stewed, skin not eaten",
                     "Lentils, from dried, fat added"],
    "starch": ["Rice, white, cooked, made with oil", "Pasta, cooked",
               "Potato, boiled, from fresh, peel not eaten, no added fat",
               "Potato, roasted, from fresh, peel not eaten, made with oil"],
    "vegetable": ["Okra, fresh, cooked, fat added", "Eggplant, cooked, fat added",
                  "Spinach, fresh, cooked with oil"],
    "dip": ["Tahini", "Hummus, plain"],
    "dairy": ["Milk, whole", "Milk, reduced fat (2%)", "Yogurt, whole milk, plain",
              "Yogurt, low fat milk, plain"],
    "fruit": ["Banana, raw", "Orange, raw", "Guava, raw", "Mango, raw", "Apple, raw", "Grapes, raw", "Date"],
}

_MAIN = ["main_protein", "starch", "vegetable", "dip"]
TEMPLATES = {
    "breakfast": ["breakfast_protein", "bread", "white_cheese"],
    "lunch": _MAIN,
    "dinner": _MAIN,
    "snacks": ["dairy", "fruit"],
}
SKIPPABLE = {"white_cheese", "dip", "dairy", "bread"}  # may be dropped if the person excludes them

# Optional fifth meal: at most one food per role, so at most one starch.
EXTRA_SNACK = ["bread", "dairy", "fruit"]
EXTRA_SNACK_TRIGGER_PCT = -10  # only when the four meals are MORE than 10% below the calorie target

# FNDDS entries standing in for an Egyptian food. They are NOT the same food.
SUBSTITUTES = {
    "Bread, pita, whole wheat": "baladi bread",
    "Cheese, Feta": "Egyptian white cheese",
    "Falafel": "taameya (the USDA recipe is chickpea and wheat flour, not fava bean)",
    "Fava beans, cooked": "foul medames (no lemon or cumin in the USDA entry)",
}


def resolve(foods: dict = FOODS) -> dict:
    """Turn descriptions into table rows. Raises LookupError listing every problem."""
    catalog = rec._catalog()
    listed = catalog[catalog["group"].notna()]
    by_name = dict(zip(listed["description"], listed["fdc_id"]))
    missing = [d for names in foods.values() for d in names if d not in by_name]
    if missing:
        raise LookupError(f"Not in the food table and allowlist: {missing}")
    return {role: catalog.loc[[by_name[d] for d in names]] for role, names in foods.items()}


def _best_extra_snack(totals: dict, targets: dict, pools: dict):
    """Try every 2-3 food snack; return the best one that brings calories closer, or None."""
    day = np.array([targets[k] for k in rec.TARGET_KEYS], float)
    shortfall = day - np.array([totals[k] for k in rec.TARGET_KEYS])
    roles = [r for r in EXTRA_SNACK if len(pools[r])]
    best = None
    for size in range(2, len(roles) + 1):
        for chosen in combinations(roles, size):
            for ids in product(*(pools[r].index for r in chosen)):
                grams, cost = rec._fit(ids, shortfall, scale_by=day)
                added = nutrifit.meal_total(zip(ids, grams))
                if abs(shortfall[0] - added["kcal"]) >= abs(shortfall[0]):
                    continue
                if best is None or cost < best[0]:
                    best = (cost, ids, grams, added)
    if best is None:
        return None
    _, ids, grams, added = best
    catalog = rec._catalog()
    items = [{"fdc_id": int(i), "description": catalog.at[i, "description"], "name_ar": catalog.at[i, "name_ar"],
              "grams": int(g), **{k: round(float(catalog.at[i, k]) * g / 100, 1) for k in rec.TARGET_KEYS}}
             for i, g in zip(ids, grams)]
    return {"items": items, "totals": {k: round(added[k], 1) for k in rec.TARGET_KEYS},
            "target": {k: round(float(v), 1) for k, v in zip(rec.TARGET_KEYS, shortfall)}}


def plan_day(targets: dict, seed: int = 0, recent_ids=(), exclude_terms=(), vegetarian: bool = False,
             no_pork: bool = False, extra_snack: bool = False) -> dict:
    """Like recommender.plan_day. With extra_snack=True a fifth meal is added only if needed.

    The result then also has "extra_snack_added" and "four_meals" (totals, errors, gaps without it).
    """
    pools = {role: table[rec._allowed(table, exclude_terms, vegetarian, no_pork)]
             for role, table in resolve().items()}
    plan = rec.plan_day(targets, seed=seed, recent_ids=recent_ids, cluster_penalty=0.0,
                        pools=pools, templates=TEMPLATES, skippable=SKIPPABLE)
    four = {k: plan[k] for k in ("totals", "error_pct", "gaps", "within_tolerance")}
    plan["four_meals"], plan["extra_snack_added"] = four, False
    if extra_snack and four["error_pct"]["kcal"] < EXTRA_SNACK_TRIGGER_PCT:
        snack = _best_extra_snack(four["totals"], targets, pools)
        if snack:
            totals = {k: round(four["totals"][k] + snack["totals"][k], 1) for k in rec.TARGET_KEYS}
            error = {k: round(100 * (totals[k] - targets[k]) / targets[k], 1) for k in rec.TARGET_KEYS}
            reach = rec.reachable_range(pools, {**TEMPLATES, "extra_snack": EXTRA_SNACK})
            plan["meals"]["extra_snack"] = snack
            plan.update(totals=totals, error_pct=error, gaps=rec.find_gaps(totals, targets, reach),
                        within_tolerance=abs(error["kcal"]) <= 10 and abs(error["protein_g"]) <= 10,
                        extra_snack_added=True)
    for meal in plan["meals"].values():
        for item in meal["items"]:
            if item["description"] in SUBSTITUTES:
                item["substitute_for"] = SUBSTITUTES[item["description"]]
    return plan
