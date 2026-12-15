import pandas as pd
import pytest

import egyptian as eg
import nutrifit as nf
import portions
import recommender as rec

TARGETS = nf.daily_targets(75, 175, 30, "male", "moderate", "maintain")


def test_every_food_resolves():
    assert {r: len(t) for r, t in eg.resolve().items()} == {r: len(n) for r, n in eg.FOODS.items()}


def test_missing_food_fails_loudly():
    with pytest.raises(LookupError, match="Baladi"):
        eg.resolve({"bread": ["Baladi bread"]})


def test_meals_use_only_their_template():
    pools = eg.resolve()
    for seed in range(6):
        plan = eg.plan_day(TARGETS, seed=seed)
        for name, meal in plan["meals"].items():
            roles = [r for i in meal["items"] for r in eg.TEMPLATES[name] if i["fdc_id"] in pools[r].index]
            assert len(roles) == len(meal["items"]) and len(set(roles)) == len(roles)
            assert 2 <= len(roles) <= 4


def test_vegetarian_lunch_is_lentils():
    plan = eg.plan_day(TARGETS, vegetarian=True)
    assert any(i["description"].startswith("Lentils") for i in plan["meals"]["lunch"]["items"])


@pytest.mark.parametrize("planner", [eg.plan_day, rec.plan_day])
@pytest.mark.parametrize("profile", [(52, 160, 22, "female", "sedentary", "lose"),
                                     (105, 180, 55, "male", "very_active", "gain")])
def test_grams_stay_inside_limits_and_misses_are_reported(planner, profile):
    plan = planner(nf.daily_targets(*profile), seed=2)
    limits = rec._catalog()
    for meal in plan["meals"].values():
        assert 2 <= len(meal["items"]) <= 4
        for item in meal["items"]:
            assert limits.at[item["fdc_id"], "min_g"] <= item["grams"] <= limits.at[item["fdc_id"], "max_g"]
    missed = {k for k, v in plan["error_pct"].items() if abs(v) > 10.05}
    assert missed <= {g["nutrient"] for g in plan["gaps"]}


def test_impossible_target_is_reported_not_forced():
    huge = {"kcal": 6000, "protein_g": 300, "fat_g": 200, "carbs_g": 750}
    gaps = {g["nutrient"]: g for g in eg.plan_day(huge)["gaps"]}
    assert gaps["kcal"]["gap"] < 0 and "limits" in gaps["kcal"]["reason"]


def test_bounds_file_matches_rules():
    saved = pd.read_csv(portions.DATA / "portion_bounds.csv")
    pd.testing.assert_frame_equal(saved, portions.build(), check_dtype=False)


def test_substitutes_are_labelled():
    for seed in range(4):
        for meal in eg.plan_day(TARGETS, seed=seed)["meals"].values():
            for item in meal["items"]:
                assert ("substitute_for" in item) == (item["description"] in eg.SUBSTITUTES)


HIGH = nf.daily_targets(105, 180, 55, "male", "very_active", "gain")


def test_extra_snack_is_off_by_default_and_not_added_when_unneeded():
    assert list(eg.plan_day(HIGH)["meals"]) == ["breakfast", "lunch", "dinner", "snacks"]
    plan = eg.plan_day(TARGETS, extra_snack=True)
    assert not plan["extra_snack_added"] and "extra_snack" not in plan["meals"]


@pytest.mark.parametrize("options", [{}, {"exclude_terms": ["milk", "yogurt"]}])
def test_extra_snack_brings_calories_closer_within_limits(options):
    base = eg.plan_day(HIGH, **options)
    plan = eg.plan_day(HIGH, extra_snack=True, **options)
    assert plan["extra_snack_added"]
    assert {k: v for k, v in plan["meals"].items() if k != "extra_snack"} == base["meals"]
    assert abs(plan["error_pct"]["kcal"]) < abs(base["error_pct"]["kcal"])
    items, limits, pools = plan["meals"]["extra_snack"]["items"], rec._catalog(), eg.resolve()
    assert 2 <= len(items) <= 4 and sum(i["fdc_id"] in pools["bread"].index for i in items) <= 1
    for i in items:
        assert limits.at[i["fdc_id"], "group"] in ("carb", "milk", "protein", "fruit")
        assert limits.at[i["fdc_id"], "min_g"] <= i["grams"] <= limits.at[i["fdc_id"], "max_g"]
