"""Portion limits in grams per serving for every allowlisted food.

ALL limits are PROTOTYPE ASSUMPTIONS, not dietary guidance, and need review by a dietitian.
basis = "owner": figure given by the project owner. basis = "proposed": chosen while building.

    python portions.py    # rewrites data/portion_bounds.csv
"""
import re
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data"

# First matching pattern wins: (regex on the FNDDS description, min g, max g, basis)
RULES = [
    (r"[Cc]ottage", 30, 100, "owner"), (r"^Falafel", 30, 90, "owner"), (r"^Potato", 100, 250, "owner"),
    (r"^Rice", 100, 250, "owner"), (r"^(Milk|Buttermilk)", 150, 300, "owner"), (r"^Tahini", 10, 30, "owner"),
    (r"^(Bread|Roll)", 50, 150, "owner"),
    (r"^(Pasta|Noodles|Bulgur|Couscous|Sweet potato)", 100, 250, "proposed"),
    (r"^Oatmeal", 150, 300, "proposed"), (r"^Cereal", 30, 60, "proposed"),
    (r"^Fava", 100, 250, "proposed"), (r"^(Lentils|Chickpeas|White beans|Kidney)", 100, 250, "proposed"),
    (r"^Egg,", 50, 150, "proposed"), (r"^Cheese", 30, 60, "proposed"), (r"^Yogurt", 100, 250, "proposed"),
    (r"^Chicken", 80, 200, "proposed"), (r"^Liver", 60, 150, "proposed"),
    (r"^(Beef|Veal|Lamb|Duck|Rabbit)", 80, 180, "proposed"),
    (r"^Fish, (tuna|sardines)", 60, 150, "proposed"), (r"^Fish", 100, 220, "proposed"),
    (r"^Shrimp", 80, 200, "proposed"),
    (r"(Lettuce|lettuce|arugula)", 30, 100, "proposed"), (r"^(Tomatoes|Cucumber), raw", 60, 200, "proposed"),
    (r"^(Carrots|Peppers|Cabbage).*, raw", 50, 150, "proposed"),
    (r"^(Okra|Eggplant|Spinach|Green beans|Green peas|Peas and|Carrots|Cauliflower|Cabbage|Beets|Peppers|"
     r"Tomatoes|Broccoli|Turnip)", 80, 200, "proposed"),
    (r"^(Date$|Raisins|Apricot, dried|Fig, dried)", 20, 50, "proposed"),
    (r"^(Watermelon|Cantaloupe|Honeydew)", 150, 300, "proposed"),
    (r"^Banana", 80, 150, "proposed"),
    (r"^(Apple|Orange|Tangerine|Grapes|Guava|Mango|Strawberries|Peach|Apricot|Fig|Plum|Pomegranate|Pear|"
     r"Grapefruit|Kiwi|Cherries)", 80, 200, "proposed"),
    (r"^Hummus", 30, 80, "proposed"), (r" oil$", 5, 15, "proposed"), (r"^Tzatziki", 30, 100, "proposed"),
    (r"^(Peanuts|Almonds|Walnuts|Pistachio|Sunflower seeds|Mixed nuts)", 10, 30, "proposed"),
]


def build() -> pd.DataFrame:
    foods = pd.read_csv(DATA / "allowlist.csv", encoding="utf-8")
    rows = []
    for fdc_id, description in zip(foods["fdc_id"], foods["description"]):
        match = next((r for r in RULES if re.search(r[0], description)), None)
        if match is None:
            raise LookupError(f"No portion limit for: {description}")
        rows.append((fdc_id, description, *match[1:]))
    return pd.DataFrame(rows, columns=["fdc_id", "description", "min_g", "max_g", "basis"])


if __name__ == "__main__":
    table = build()
    table.to_csv(DATA / "portion_bounds.csv", index=False)
    print(len(table), table["basis"].value_counts().to_dict())
