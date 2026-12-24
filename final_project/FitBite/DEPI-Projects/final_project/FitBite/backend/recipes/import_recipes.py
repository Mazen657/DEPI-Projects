#!/usr/bin/env python3
"""Check and import recipes into Postgres.

    python recipes/import_recipes.py --dry-run          # report only, nothing written
    python recipes/import_recipes.py                    # import every recipe whose ingredients all exist in `foods`
    python recipes/import_recipes.py --offline          # no DB: use backend/seed_foods.sql as the foods table (testing)

Rules (on purpose strict, nutrition numbers must never be guessed):
  * an ingredient is linked to `foods` by its EXACT food_name (case-insensitive). No fuzzy matching here.
  * a recipe with any missing ingredient is NOT imported; the missing ones go to missing_ingredients.csv
    so they can be added to `foods` from USDA first.
  * every imported recipe starts with reviewed = false (re-importing resets it).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
MEALS = {"breakfast", "lunch", "dinner", "snack"}
SEED_ROW = re.compile(r"\(\s*'((?:[^']|'')*)'\s*,\s*'((?:[^']|'')*)'\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\)")


def load_foods_offline() -> dict[str, dict]:
    text = (BACKEND / "seed_foods.sql").read_text(encoding="utf-8")
    foods = {}
    for i, m in enumerate(SEED_ROW.finditer(text), 1):
        name = m.group(1).replace("''", "'")
        foods[name.lower()] = dict(food_id=i, food_name=name, name_ar=m.group(2), calories_per_100g=float(m.group(3)),
                                   protein_per_100g=float(m.group(4)), carbs_per_100g=float(m.group(5)), fats_per_100g=float(m.group(6)))
    return foods


def load_foods_db(conn) -> dict[str, dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT food_id, food_name, name_ar, calories_per_100g, protein_per_100g, carbs_per_100g, fats_per_100g FROM foods")
        cols = [c[0] for c in cur.description]
        return {r[1].lower(): dict(zip(cols, r)) for r in cur.fetchall()}


def validate(r: dict) -> list[str]:
    errs = []
    for k in ("slug", "name_ar", "name_en", "meal_types", "servings", "serving_label_ar", "total_yield_g", "ingredients", "steps_ar"):
        if not r.get(k):
            errs.append(f"missing field {k}")
    if not set(r.get("meal_types") or []) <= MEALS:
        errs.append("bad meal_types")
    for ing in r.get("ingredients", []):
        if "food" in ing:
            if not isinstance(ing.get("grams"), (int, float)) or ing["grams"] <= 0:
                errs.append(f"bad grams for {ing.get('food')}")
        elif not ing.get("seasoning_ar"):
            errs.append("ingredient with neither food nor seasoning_ar")
    return errs


def nutrition(r: dict, foods: dict[str, dict]) -> dict | None:
    tot = dict(kcal=0.0, p=0.0, c=0.0, f=0.0)
    for ing in r["ingredients"]:
        if "food" not in ing:
            continue
        f = foods.get(ing["food"].lower())
        if f is None:
            return None
        g = ing["grams"] / 100
        tot["kcal"] += f["calories_per_100g"] * g; tot["p"] += f["protein_per_100g"] * g
        tot["c"] += f["carbs_per_100g"] * g; tot["f"] += f["fats_per_100g"] * g
    n = r["servings"]
    return {"kcal": round(tot["kcal"] / n), "protein": round(tot["p"] / n, 1), "carbs": round(tot["c"] / n, 1),
            "fats": round(tot["f"] / n, 1), "serving_g": round(r["total_yield_g"] / n),
            "kcal_100g": round(tot["kcal"] / r["total_yield_g"] * 100)}


def import_one(cur, r: dict, foods: dict[str, dict]) -> None:
    cur.execute(
        """INSERT INTO recipes (slug,name_ar,name_en,description_ar,meal_types,servings,serving_label_ar,total_yield_g,
                                prep_minutes,cook_minutes,tags,serve_with_ar,review_notes_ar)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (slug) DO UPDATE SET name_ar=EXCLUDED.name_ar, name_en=EXCLUDED.name_en, description_ar=EXCLUDED.description_ar,
             meal_types=EXCLUDED.meal_types, servings=EXCLUDED.servings, serving_label_ar=EXCLUDED.serving_label_ar,
             total_yield_g=EXCLUDED.total_yield_g, prep_minutes=EXCLUDED.prep_minutes, cook_minutes=EXCLUDED.cook_minutes,
             tags=EXCLUDED.tags, serve_with_ar=EXCLUDED.serve_with_ar, review_notes_ar=EXCLUDED.review_notes_ar,
             reviewed=false, reviewed_by=NULL
           RETURNING recipe_id""",
        (r["slug"], r["name_ar"], r["name_en"], r.get("description_ar", ""), r["meal_types"], r["servings"], r["serving_label_ar"],
         r["total_yield_g"], r.get("prep_minutes"), r.get("cook_minutes"), r.get("tags", []), r.get("serve_with_ar", ""),
         r.get("review_notes_ar", "")))
    rid = cur.fetchone()[0]
    cur.execute("DELETE FROM recipe_ingredients WHERE recipe_id=%s", (rid,))
    cur.execute("DELETE FROM recipe_steps WHERE recipe_id=%s", (rid,))
    for pos, ing in enumerate(r["ingredients"], 1):
        if "food" in ing:
            cur.execute("INSERT INTO recipe_ingredients (recipe_id,position,food_id,grams,note_ar) VALUES (%s,%s,%s,%s,%s)",
                        (rid, pos, foods[ing["food"].lower()]["food_id"], ing["grams"], ing.get("note_ar", "")))
        else:
            cur.execute("INSERT INTO recipe_ingredients (recipe_id,position,label_ar) VALUES (%s,%s,%s)", (rid, pos, ing["seasoning_ar"]))
    for n, text in enumerate(r["steps_ar"], 1):
        cur.execute("INSERT INTO recipe_steps (recipe_id,step_no,text_ar) VALUES (%s,%s,%s)", (rid, n, text))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "recipes_batch1.json"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--offline", action="store_true", help="use seed_foods.sql instead of the database (implies --dry-run)")
    a = ap.parse_args()

    recipes = json.loads(Path(a.file).read_text(encoding="utf-8"))["recipes"]
    conn = None
    if a.offline:
        foods, a.dry_run = load_foods_offline(), True
    else:
        import psycopg2
        from dotenv import load_dotenv
        load_dotenv(BACKEND / ".env")
        conn = psycopg2.connect(os.environ["DATABASE_URL"])
        foods = load_foods_db(conn)

    master = {row["food_name"].lower(): row for row in csv.DictReader(open(HERE / "ingredient_master.csv", encoding="utf-8"))}
    missing: dict[str, list[str]] = {}
    ready: list[dict] = []
    print(f"{len(foods)} foods in the table, {len(recipes)} recipes in the file\n")
    for r in recipes:
        errs = validate(r)
        miss = [i["food"] for i in r["ingredients"] if "food" in i and i["food"].lower() not in foods]
        for m in miss:
            missing.setdefault(m, []).append(r["slug"])
        if errs:
            print(f"  ERROR   {r['slug']}: {'; '.join(errs)}")
        elif miss:
            print(f"  WAITING {r['slug']}: needs {len(miss)} food(s): {', '.join(miss)}")
        else:
            n = nutrition(r, foods)
            ready.append(r)
            print(f"  READY   {r['slug']}: {n['kcal']} kcal | P {n['protein']} C {n['carbs']} F {n['fats']} per serving "
                  f"({n['serving_g']} g, {n['kcal_100g']} kcal/100g)")

    unknown = [m for m in missing if m.lower() not in master]
    if unknown:
        print("\nWARNING: not described in ingredient_master.csv:", ", ".join(unknown))
    out = HERE / "missing_ingredients.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["food_name", "name_ar", "usda_query", "kcal_min", "kcal_max", "used_in"])
        for name, used in sorted(missing.items()):
            m = master.get(name.lower(), {})
            w.writerow([name, m.get("name_ar", ""), m.get("usda_query", ""), m.get("kcal_min", ""), m.get("kcal_max", ""), " ".join(sorted(set(used)))])
    print(f"\n{len(missing)} missing ingredient(s) -> {out.name}; {len(ready)} recipe(s) ready")

    if a.dry_run or not ready:
        print("dry run: nothing written" if a.dry_run else "nothing to import")
        return 0
    with conn:
        with conn.cursor() as cur:
            for r in ready:
                import_one(cur, r, foods)
    print(f"imported {len(ready)} recipe(s) (reviewed = false)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
