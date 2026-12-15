"""Rebuild data/processed/ from the raw USDA FoodData Central (FNDDS) CSV files.

    python build_data.py              # full build (needs data/raw/food_nutrient.csv)
    python build_data.py --meta-only  # only food_meta.csv, from the existing foods_macros.csv
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

# column -> (FDC nutrient.id, legacy nutrient_nbr). Checked against data/raw/nutrient.csv.
NUTRIENTS = {
    "protein_g": (1003, 203),
    "fat_g": (1004, 204),
    "carbs_g": (1005, 205),
    "kcal": (1008, 208),
    "fiber_g": (1079, 291),
}
MAX_KCAL_DIFF = 50.0
COLUMNS = ["fdc_id", "description", "protein_g", "fat_g", "carbs_g", "kcal", "kcal_diff", "fiber_g"]


def build_macros(food: pd.DataFrame, food_nutrient: pd.DataFrame) -> pd.DataFrame:
    """Pivot nutrient rows to one row per food (per 100 g) and apply the Atwater cross-check."""
    ids = set(food_nutrient["nutrient_id"].unique())
    # USDA files use either nutrient.id or nutrient_nbr in this column; accept exactly one.
    found = [i for i in (0, 1) if all(NUTRIENTS[c][i] in ids for c in ("protein_g", "fat_g", "carbs_g", "kcal"))]
    if len(found) != 1:
        raise ValueError("Cannot tell which nutrient numbering food_nutrient.csv uses.")
    code_to_col = {codes[found[0]]: col for col, codes in NUTRIENTS.items()}

    rows = food_nutrient[food_nutrient["nutrient_id"].isin(code_to_col)]
    if rows.duplicated(["fdc_id", "nutrient_id"]).any():
        raise ValueError("Duplicate (fdc_id, nutrient_id) rows in food_nutrient.csv.")
    wide = rows.pivot(index="fdc_id", columns="nutrient_id", values="amount").rename(columns=code_to_col)
    wide = wide.reindex(columns=list(NUTRIENTS))

    survey = food[food["data_type"] == "survey_fndds_food"][["fdc_id", "description"]]
    out = survey.merge(wide, left_on="fdc_id", right_index=True, how="inner")
    out = out.dropna(subset=["protein_g", "fat_g", "carbs_g", "kcal"])
    out["kcal_diff"] = out["kcal"] - (4 * out["protein_g"] + 4 * out["carbs_g"] + 9 * out["fat_g"])
    out = out[out["kcal_diff"].abs() <= MAX_KCAL_DIFF]
    return out[COLUMNS].sort_values("fdc_id").reset_index(drop=True)


def build_meta(macros: pd.DataFrame, raw: Path = RAW) -> pd.DataFrame:
    """Per food: WWEIA category, USDA default portion weight, and ingredient names."""
    survey = pd.read_csv(raw / "survey_fndds_food.csv")[["fdc_id", "wweia_category_number"]]
    cats = pd.read_csv(raw / "wweia_food_category.csv")
    portions = pd.read_csv(raw / "food_portion.csv")
    default = portions[(portions["portion_description"] == "Quantity not specified") & (portions["gram_weight"] > 0)]
    default = default.drop_duplicates("fdc_id")[["fdc_id", "gram_weight"]].rename(columns={"gram_weight": "default_g"})
    inputs = pd.read_csv(raw / "input_food.csv").dropna(subset=["sr_description"])
    ingredients = inputs.groupby("fdc_id")["sr_description"].agg(" | ".join).rename("ingredients")

    meta = macros[["fdc_id"]].merge(survey, on="fdc_id", how="left")
    meta = meta.merge(cats, left_on="wweia_category_number", right_on="wweia_food_category", how="left")
    meta = meta.merge(default, on="fdc_id", how="left").merge(ingredients, left_on="fdc_id", right_index=True, how="left")
    meta = meta.rename(columns={"wweia_category_number": "category_id", "wweia_food_category_description": "category"})
    return meta[["fdc_id", "category_id", "category", "default_g", "ingredients"]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meta-only", action="store_true")
    args = parser.parse_args()
    PROCESSED.mkdir(parents=True, exist_ok=True)

    if args.meta_only:
        macros = pd.read_csv(PROCESSED / "foods_macros.csv")
    else:
        source = RAW / "food_nutrient.csv"
        if not source.exists():
            sys.exit(f"Missing {source}. See 'Rebuilding the data' in README.md. Nothing was changed.")
        macros = build_macros(
            pd.read_csv(RAW / "food.csv"),
            pd.read_csv(source, usecols=["fdc_id", "nutrient_id", "amount"]),
        )
        if macros.empty:
            sys.exit("Build produced no rows: do the fdc_ids in food.csv and food_nutrient.csv match?")
        macros.to_csv(PROCESSED / "foods_macros.csv", index=False)
        print(f"foods_macros.csv: {len(macros)} rows")

    meta = build_meta(macros)
    meta.to_csv(PROCESSED / "food_meta.csv", index=False)
    print(f"food_meta.csv: {len(meta)} rows")


if __name__ == "__main__":
    main()
