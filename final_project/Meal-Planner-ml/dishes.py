"""Egyptian dishes CALCULATED FROM RECIPE, not laboratory measurements.

The recipes (ingredient grams) are prototype recipes written for this project, not from a published
source. Finished weight is assumed to equal the sum of ingredient weights (no evaporation or
absorption is modelled). Ingredients are mostly already-cooked USDA entries to limit that error.
    python dishes.py   # rewrites data/dishes.json
"""
import json
from nutrifit import DATA, load_foods

KEYS = ("kcal", "protein_g", "fat_g", "carbs_g", "fiber_g")
R, P, L, O, T = ("Rice, white, cooked, no added fat", "Pasta, cooked", "Lentils, from dried, no added fat",
                 "Onions, cooked, no added fat", "Tomato sauce, for use with vegetables")
G, W, GH, OIL = "Garlic, raw", "Water, NFS", "Ghee, clarified butter", "Vegetable oil, NFS"
LEM, PAR, BEEF = "Lemon juice, 100%, freshly squeezed", "Parsley, raw", "Beef, ground"
RECIPES = {
    "koshari": ("كشري", {R: 300, P: 200, L: 200, "Chickpeas, from dried, no added fat": 80, T: 200, O: 60, OIL: 40, G: 10, "Vinegar": 15}),
    "molokhia": ("ملوخية", {"Bitter melon, horseradish, jute, or radish leaves, cooked": 300, "Soup, broth": 600, G: 15, GH: 25}),
    "mahshi_cabbage": ("محشي كرنب", {"Cabbage, green, cooked, no added fat": 400, R: 400, T: 200, O: 80, PAR: 30, "Cilantro, raw": 30, OIL: 40}),
    "hawawshi": ("حواوشي", {"Bread, pita": 200, BEEF: 200, "Onions, raw": 60, "Peppers, sweet, green, raw": 40, PAR: 20, OIL: 15}),
    "rice_with_milk": ("أرز باللبن", {R: 200, "Milk, whole": 600, "Sugar, white, granulated or lump": 70}),
    "bamia_with_meat": ("بامية باللحمة", {"Okra, frozen, cooked, no added fat": 400, "Beef, stew meat": 200, T: 200, O: 80, G: 10, GH: 20}),
    "lentil_soup": ("شوربة عدس", {L: 300, W: 450, O: 60, "Carrots, fresh, cooked, no added fat": 80, GH: 15}),
    "foul_with_oil": ("فول بالزيت والليمون", {"Fava beans, cooked": 300, "Olive oil": 20, LEM: 20, "Tomatoes, raw": 60, G: 5}),
    "shakshouka": ("شكشوكة", {"Egg, whole, boiled or poached": 200, "Tomatoes, fresh, cooked": 250, O: 60, "Peppers, green, cooked": 50, OIL: 20}),
    "egyptian_salad": ("سلطة بلدي", {"Tomatoes, raw": 200, "Cucumber, raw": 200, "Onions, raw": 50, PAR: 20, LEM: 20, OIL: 15}),
    "pasta_minced_meat": ("مكرونة باللحمة المفرومة", {P: 500, BEEF: 200, T: 200, O: 60, OIL: 15}),
    "baba_ghanoush": ("بابا غنوج", {"Eggplant, cooked, no added fat": 300, "Tahini": 50, LEM: 25, G: 8}),
    "white_beans_stew": ("فاصوليا بيضاء بالصلصة", {"White beans, from dried, no added fat": 400, T: 200, O: 60, GH: 20}),
    "rice_with_lentils": ("أرز بالعدس", {R: 300, L: 200, "Onions, cooked, fat added": 80, OIL: 15}),
}
LEFT_OUT = {"feteer": "no plain wheat flour or pastry dough entry in the food table",
            "fava-bean taameya": "frying oil absorption is unknown; only chickpea 'Falafel' exists"}
SUBSTITUTES = {"molokhia": "jute leaves use USDA's combined 'bitter melon, horseradish, jute, or radish leaves' entry",
               "hawawshi": "US pita stands in for baladi bread; baking moisture loss is not modelled"}

def compute(recipe: dict) -> dict:
    """Values per 100 g of the finished dish. Raises LookupError on a missing ingredient."""
    foods = load_foods().set_index("description")
    missing = [d for d in recipe if d not in foods.index]
    if missing:
        raise LookupError(f"Missing ingredients: {missing}")
    weight = sum(recipe.values())
    return {k: round(sum(foods.at[d, k] * g for d, g in recipe.items()) / weight, 2) for k in KEYS}

def build() -> list:
    return [{"id": key, "name_ar": name, "label": "calculated from recipe", "batch_g": sum(r.values()),
             "recipe_g": r, "per_100g": compute(r), "note": SUBSTITUTES.get(key, "")}
            for key, (name, r) in RECIPES.items()]

if __name__ == "__main__":
    (DATA.parent / "dishes.json").write_text(json.dumps(build(), ensure_ascii=False, indent=1), encoding="utf-8")
    for d in build():
        print(d["id"], d["per_100g"]["kcal"], d["per_100g"]["protein_g"])
