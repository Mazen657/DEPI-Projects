"""NutriFit core logic. All outputs are estimates for healthy adults, not medical advice."""
from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data" / "processed"

ACTIVITY_FACTORS = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725, "very_active": 1.9}
GOALS = ("lose", "maintain", "gain")
MIN_BMI_FOR_DEFICIT = 18.5
MAX_DEFICIT_KCAL = 500
MAX_DEFICIT_FRACTION = 0.20
SURPLUS_KCAL = 300
KCAL_FLOOR = {"female": 1200, "male": 1500}
PROTEIN_G_PER_KG = {"lose": 1.8, "maintain": 1.6, "gain": 1.8}
PROTEIN_REFERENCE_BMI = 25.0
MAX_PROTEIN_FRACTION = 0.35
FAT_FRACTION = 0.30


def _check(name, value, low, high):
    if not (low <= value <= high):  # also rejects NaN
        raise ValueError(f"{name} must be between {low} and {high}, got {value}")


def _check_body(weight_kg, height_cm):
    _check("weight_kg", weight_kg, 30, 300)
    _check("height_cm", height_cm, 120, 230)


def bmi(weight_kg: float, height_cm: float) -> float:
    """Body mass index, kg/m^2."""
    _check_body(weight_kg, height_cm)
    return weight_kg / (height_cm / 100) ** 2


def bmr(weight_kg: float, height_cm: float, age: int, sex: str) -> float:
    """Estimated resting energy use in kcal/day (Mifflin-St Jeor, 1990). Adults only."""
    _check_body(weight_kg, height_cm)
    _check("age", age, 18, 80)
    offsets = {"male": 5, "female": -161}
    if sex not in offsets:
        raise ValueError("sex must be 'male' or 'female' (the equation has no other form)")
    return 10 * weight_kg + 6.25 * height_cm - 5 * age + offsets[sex]


def tdee(bmr_kcal: float, activity: str) -> float:
    """Estimated total daily energy use: BMR times an activity factor."""
    if activity not in ACTIVITY_FACTORS:
        raise ValueError(f"activity must be one of {list(ACTIVITY_FACTORS)}")
    return bmr_kcal * ACTIVITY_FACTORS[activity]


def effective_goal(goal: str, weight_kg: float, height_cm: float) -> str:
    """The goal actually used: 'lose' becomes 'maintain' when BMI is below 18.5."""
    if goal not in GOALS:
        raise ValueError(f"goal must be one of {GOALS}")
    if goal == "lose" and bmi(weight_kg, height_cm) < MIN_BMI_FOR_DEFICIT:
        return "maintain"
    return goal


def target_kcal(tdee_kcal: float, goal: str, weight_kg: float, height_cm: float, sex: str) -> float:
    """Daily calorie target. Never below TDEE when BMI < 18.5."""
    goal = effective_goal(goal, weight_kg, height_cm)
    if sex not in KCAL_FLOOR:
        raise ValueError("sex must be 'male' or 'female'")
    if goal == "maintain":
        return tdee_kcal
    if goal == "gain":
        return tdee_kcal + SURPLUS_KCAL
    deficit = min(MAX_DEFICIT_KCAL, MAX_DEFICIT_FRACTION * tdee_kcal)
    # The floor limits the deficit but never pushes the target above TDEE.
    return max(tdee_kcal - deficit, min(KCAL_FLOOR[sex], tdee_kcal))


def macro_targets(kcal: float, weight_kg: float, height_cm: float, goal: str) -> dict:
    """Daily protein, fat and carbohydrate targets in grams."""
    _check("kcal", kcal, 800, 6000)
    goal = effective_goal(goal, weight_kg, height_cm)
    reference_kg = min(weight_kg, PROTEIN_REFERENCE_BMI * (height_cm / 100) ** 2)
    protein = min(PROTEIN_G_PER_KG[goal] * reference_kg, MAX_PROTEIN_FRACTION * kcal / 4)
    fat = FAT_FRACTION * kcal / 9
    carbs = (kcal - 4 * protein - 9 * fat) / 4
    return {"kcal": kcal, "protein_g": protein, "fat_g": fat, "carbs_g": carbs}


def daily_targets(weight_kg, height_cm, age, sex, activity, goal) -> dict:
    """Everything above in one call, plus notes about any safety adjustment."""
    base = bmr(weight_kg, height_cm, age, sex)
    total = tdee(base, activity)
    used = effective_goal(goal, weight_kg, height_cm)
    kcal = target_kcal(total, goal, weight_kg, height_cm, sex)
    notes = []
    if used != goal:
        notes.append("BMI is below 18.5, so no calorie deficit was applied.")
    elif goal == "lose" and kcal > total - min(MAX_DEFICIT_KCAL, MAX_DEFICIT_FRACTION * total) + 1e-9:
        notes.append("The deficit was reduced because of the minimum calorie floor.")
    return {**macro_targets(kcal, weight_kg, height_cm, used), "bmr": base, "tdee": total,
            "goal_used": used, "notes": notes}


@lru_cache(maxsize=1)
def _load_foods() -> pd.DataFrame:
    return pd.read_csv(DATA / "foods_macros.csv")


def load_foods() -> pd.DataFrame:
    """The processed food table (a copy), all nutrient values per 100 g."""
    return _load_foods().copy()


def search_food(query: str, limit: int = 10) -> pd.DataFrame:
    """Foods whose description contains every word of the query; shortest names first."""
    words = query.lower().replace(",", " ").split()
    foods = _load_foods()
    if not words or limit <= 0:
        return foods.iloc[0:0].copy()
    text = foods["description"].str.lower()
    mask = pd.Series(True, index=foods.index)
    for word in words:
        mask &= text.str.contains(word, regex=False)
    order = text[mask].str.len().sort_values(kind="stable").index[:limit]
    return foods.loc[order].reset_index(drop=True)


def meal_total(items) -> dict:
    """Totals for a list of (fdc_id, grams) pairs."""
    foods = _load_foods().set_index("fdc_id")
    total = dict.fromkeys(("kcal", "protein_g", "fat_g", "carbs_g", "fiber_g"), 0.0)
    for fdc_id, grams in items:
        if fdc_id not in foods.index:
            raise KeyError(f"Unknown fdc_id: {fdc_id}")
        _check("grams", grams, 0, 5000)
        for key in total:
            total[key] += float(foods.at[fdc_id, key]) * grams / 100
    return total


def high_protein_foods(n: int = 20, min_protein_g: float = 15.0) -> pd.DataFrame:
    """Foods ranked by protein per 100 kcal, among those with enough protein per 100 g."""
    foods = _load_foods()
    foods = foods[(foods["protein_g"] >= min_protein_g) & (foods["kcal"] > 0)].copy()
    foods["protein_per_100kcal"] = 100 * foods["protein_g"] / foods["kcal"]
    return foods.sort_values(["protein_per_100kcal", "fdc_id"], ascending=[False, True]).head(n).reset_index(drop=True)
