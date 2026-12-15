"""Household units. Gram weights are USDA FNDDS portion weights (data/raw/food_portion.csv)."""
import re
from functools import lru_cache
import pandas as pd
import recommender as rec
from nutrifit import DATA

PREFERRED = [(r"1 egg", "بيضة"), (r"1 banana", "موزة"), (r"1 date", "بلحة"), (r"1 fruit", "ثمرة"),
             (r"1 patty", "قرص"), (r"1 medium pita", "رغيف"), (r"1 medium/regular.*roll", "رغيف فينو"),
             (r"1 tablespoon", "ملعقة كبيرة"), (r"1 cup(, cooked)?", "كوب")]

@lru_cache(maxsize=1)
def table() -> dict:
    """fdc_id -> {unit, grams, source, approximate}. Foods with no listed portion have no unit."""
    portions = pd.read_csv(DATA.parent / "raw" / "food_portion.csv")
    catalog = rec._catalog()
    out = {}
    for fdc_id, group in portions[portions.fdc_id.isin(catalog.index[catalog.group.notna()])].groupby("fdc_id"):
        for pattern, arabic in PREFERRED:
            hit = group[group.portion_description.str.fullmatch(pattern, na=False) & (group.gram_weight > 0)]
            food = catalog.loc[fdc_id]
            solid = food["group"] == "protein" and not food["description"].startswith(("Yogurt", "Lentils", "Chickpeas", "White beans", "Kidney", "Fava"))
            if arabic == "كوب" and solid:
                continue  # meat, fish and cheese are not measured in cups
            if len(hit):
                row = hit.iloc[0]
                stand_in = "pita" in row.portion_description  # US pita, not a measured baladi loaf
                out[int(fdc_id)] = {"unit": arabic, "grams": float(row.gram_weight), "approximate": stand_in,
                    "source": f"USDA FNDDS portion '{row.portion_description}'" + (" (approximation for baladi bread)" if stand_in else "")}
                break
    return out

def label(fdc_id: int, grams: float) -> str:
    """e.g. '2 × بيضة (100 جم)'. Counts are rounded to halves; ≈ marks a rounded or stand-in value."""
    unit = table().get(fdc_id)
    count = round(2 * grams / unit["grams"]) / 2 if unit else 0
    if not count:
        return f"{grams:g} جم"
    rough = unit["approximate"] or abs(count * unit["grams"] - grams) > 0.05 * grams
    return f"{'≈ ' if rough else ''}{count:g} × {unit['unit']} ({grams:g} جم)"

if __name__ == "__main__":
    pd.DataFrame([{"fdc_id": k, **v} for k, v in table().items()]).to_csv(DATA.parent / "units.csv", index=False)
    print(len(table()), "foods have a unit")
