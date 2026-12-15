# NutriFit AI

Calorie and macro estimates and Egyptian-style day plans from USDA FNDDS data, with a small Arabic web page.
**Everything is an estimate, not medical or dietary advice. Prototype: not ready for real users.**

## Setup and run

Tested with Python 3.12.3 on Linux.

```bash

source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                    # open http://127.0.0.1:5000
pytest                           # tests
python evaluate.py               # model measurements, a few minutes
python build_data.py             # rebuild the food table from data/raw
python portions.py && python units.py && python dishes.py   # rebuild derived files
```

`app.py` runs Flask's development server for local use only. Deployment is not included.

```python
import nutrifit, egyptian
targets = nutrifit.daily_targets(70, 172, 29, "female", "light", "maintain")
plan = egyptian.plan_day(targets, seed=1, extra_snack=False)   # four meals by default
```

## Files

| Path | What it does |
|---|---|
| `build_data.py` | Rebuilds `foods_macros.csv` (5,339 foods per 100 g). Run on the real `food_nutrient.csv`, it matched the existing table |
| `nutrifit.py` | BMI, BMR, TDEE, target with BMI guard, macros, search, meal totals |
| `recommender.py` | Gram optimiser, general planner, gap report, similar foods, k-means |
| `egyptian.py` | Egyptian templates and the optional extra snack |
| `data/allowlist.csv` | The 150 foods that may be suggested, with Arabic names |
| `portions.py`, `data/portion_bounds.csv` | Gram limits per food |
| `units.py`, `data/units.csv` | Household units |
| `dishes.py`, `data/dishes.json` | 14 dishes calculated from recipe |
| `app.py`, `templates/`, `static/` | Arabic web page and PDF |
| `tests/`, `reports/` | Tests and saved measurements |

## Egyptian plans and portions

The allowlist is a hand-picked judgement of common foods, not survey data. Each meal has 2-4 foods.
Breakfast has white cheese beside another protein, a deliberate exception to "one protein".
The extra snack (bread, dairy, fruit) is off by default and added only when four meals are more
than 10% under the calorie target and it closes some of the gap.

On 54 made-up profiles (Step 3 run), four meals were within 10% for calories on 52, protein 54, fat 47,
carbs 42. With the optional snack: 54, 54, 47, 44. Missed targets are listed in `plan["gaps"]`.
Portion limits are never loosened to hit a target.

## Web page

Form, summary strip (green within 5%, amber within 15%, red beyond) and meal cards. No JavaScript.
"بدّل" swaps one food for a close one with similar calories. "مش عايز ده" excludes it and replans that
meal and the later ones. Exclusions are checkboxes because free Arabic text would not match the English
food data. The last inputs (including weight and age) are kept in a browser cookie for 30 days.
Saving produces a PDF. A deficit plan is refused when BMI is under 18.5.

## Dishes

Values per 100 g = sum of ingredient values / sum of ingredient weights. **Calculated from recipe, not
laboratory measurements.** The recipe amounts in `dishes.py` are prototypes written for this project,
with no published source, and need a cook's review. Water loss or gain in cooking is not modelled.
Left out: feteer (no plain flour or pastry entry) and fava-bean taameya (frying oil absorption unknown).
Molokhia uses USDA's combined jute/radish/bitter-melon leaves entry. Dishes are a reference table and
are **not** used by the planner or shown on the web page. Nutrition Institute tables were not used.

## Where every Egyptian value comes from

| Value | Source |
|---|---|
| Nutrients per 100 g | USDA FoodData Central, FNDDS; matched by exact description |
| Arabic names, allowlist, meal templates | Written for this project; need review by a native speaker and a dietitian |
| Baladi bread, white cheese, taameya, foul | **Substitutes**: whole-wheat pita, feta, chickpea falafel, plain cooked fava beans |
| Gram limits: cottage cheese 30-100, falafel 30-90, potato 100-250, rice 100-250, milk 150-300, tahini 10-30, bread 50-150 | Project owner's figures, prototype assumptions |
| All other gram limits | Proposed while building, **prototype assumptions** (`basis` column) |
| Egg, banana, cup, tablespoon and other unit weights | USDA FNDDS `food_portion.csv`; the portion name is in `units.csv` |
| Baladi loaf unit | **Approximation**: USDA medium pita. No Egyptian loaf weight was available |
| Dish recipes | This project, unsourced prototypes |

## Assumptions and where they came from

| Assumption | Source |
|---|---|
| BMR: 10·kg + 6.25·cm − 5·age + 5 (male) or − 161 (female) | Mifflin et al., Am J Clin Nutr 1990;51:241-7 |
| Activity factors 1.2 / 1.375 / 1.55 / 1.725 / 1.9 | Widely used convention in online calculators; **not** part of the Mifflin study |
| Underweight is BMI < 18.5; no deficit then | Standard WHO/NHLBI category |
| Calorie floor 1200 (female) / 1500 (male), never above TDEE | Lower ends of the 1200-1500 / 1500-1800 kcal ranges in US obesity guidance |
| Deficit: 500 kcal, at most 20% of TDEE | 500 is a common guidance figure; the 20% cap is **our choice** |
| Surplus: 300 kcal | **Our choice** |
| Protein 1.6 g/kg (maintain), 1.8 (lose, gain) | Within 1.4-2.0 g/kg, ISSN position stand 2017, written for **exercising** people; applying it to sedentary users is our choice |
| Protein weight capped at the weight for BMI 25; protein at most 35% of kcal | Cap on weight is **our heuristic** (underestimates for very muscular people); 35% is the AMDR upper limit |
| Fat 30% of kcal, carbs the remainder | Inside the AMDR fat range 20-35%; the exact value is our choice. Carbs are not separately forced into the AMDR range |
| Meals get 25 / 35 / 30 / 10% of **every** macro | Project brief |
| Ages 18-80 only; 30-300 kg; 120-230 cm; 800-6000 kcal | Our input limits (the Mifflin sample was about 19-78) |
| Atwater 4/4/9 and the 50 kcal cut-off | Existing project pipeline |
| Typical portion = USDA "Quantity not specified" weight | FNDDS survey default. It is **not** a recommended serving |
| Which categories make up each meal, portion multipliers, excluded words, fit weights | **Our hand-written rules** (top of `recommender.py`) |

## Models and evaluation

Nearest neighbours (swaps) and k-means with 8 clusters (variety in the general planner) are trained on
the 5,313 foods with calories, using protein/fat/carb energy shares, log calories and log fibre. They
use no user data; collaborative filtering would need real usage logs and is not used.
Same USDA category among 10 neighbours: 35.5% (chance 1.4%). Silhouette 0.26, so clusters overlap a lot.
Neither judges taste or meal fit. The Egyptian planner does not use k-means.

General planner (`reports/evaluation.json`, rerun with the allowlist and limits): 98% of 54 profiles
within 10% on calories and protein (one random combination: 33%). **Vegetarian: 85%. Seven-day plans
that avoid recent foods: 80%** (99% without that memory). The small allowlist trades accuracy for variety.

## Known limits

- A dietitian must review targets, portions, recipes and sample plans. No person has rated the meals.
- No screening for pregnancy, eating disorders, diabetes, kidney disease or medication.
- Exclusions match words. **Not an allergy filter and not halal certification.** There is no vegan option.
- No micronutrient, sodium, sugar or fibre targets. No costs or seasons.
- Very active people often fall short on carbs; small sedentary people can go over on fat.
- "Lose" has no goal weight or stopping point.
- The web app has no accounts, HTTPS, CSRF protection or rate limits. Saving stores nothing on the server.
- The web page has not been checked in a real browser or on a phone.

## Licences

**Data:** USDA FoodData Central (FNDDS), public domain, CC0 1.0. Please cite U.S. Department of
Agriculture, Agricultural Research Service, FoodData Central. **Font:** Cairo, SIL Open Font License 1.1
(`static/Cairo-OFL.txt`). **Libraries**, as installed for testing (check the fpdf2 LGPL terms before
distributing; binary packages bundle further components with their own licence files):

| Library | Version | Licence |
|---|---|---|
| blinker | 1.9.0 | MIT License |
| click | 8.5.1 | BSD-3-Clause |
| cloudpickle | 3.1.3 | BSD-3-Clause |
| Flask | 3.1.3 | BSD-3-Clause |
| fonttools | 4.69.1 | MIT |
| fpdf2 | 2.9.0 | LGPL-3.0-only |
| iniconfig | 2.3.1 | MIT |
| itsdangerous | 2.2.0 | BSD License |
| Jinja2 | 3.1.6 | BSD License |
| joblib | 1.6.0 | BSD-3-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| narwhals | 2.31.0 | MIT |
| numpy | 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.0.6 | BSD 3-Clause License |
| pillow | 13.0.0 | MIT-CMU |
| pluggy | 1.7.0 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pytest | 9.1.1 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| scipy | 1.18.1 | BSD-3-Clause |
| threadpoolctl | 3.8.0 | BSD-3-Clause |
| tzdata | 2026.6 | Apache-2.0 |
| uharfbuzz | 0.57.0 | Apache License 2.0 |
| Werkzeug | 3.1.9 | BSD-3-Clause |
