import re

import pytest

import nutrifit as nf
import recommender as rec

TARGETS = nf.daily_targets(75, 175, 30, "male", "moderate", "maintain")


def items(plan):
    return [i for meal in plan["meals"].values() for i in meal["items"]]


@pytest.fixture(scope="module")
def plan():
    return rec.plan_day(TARGETS, seed=1)


def test_structure_and_totals(plan):
    assert list(plan["meals"]) == ["breakfast", "lunch", "dinner", "snacks"]
    assert all(i["grams"] > 0 for i in items(plan))
    total = nf.meal_total([(i["fdc_id"], i["grams"]) for i in items(plan)])
    assert plan["totals"]["kcal"] == pytest.approx(total["kcal"], abs=1)


@pytest.mark.parametrize("profile", [(52, 160, 22, "female", "sedentary", "lose"),
                                     (75, 175, 30, "male", "moderate", "maintain"),
                                     (100, 185, 45, "male", "very_active", "gain")])
def test_close_to_targets(profile):
    result = rec.plan_day(nf.daily_targets(*profile), seed=3)
    # Strict portion limits can put a target out of reach; then it must be reported.
    reported = {g["nutrient"] for g in result["gaps"]}
    for key, error in result["error_pct"].items():
        assert abs(error) <= 10.05 or key in reported
    if profile[0] == 75:  # an average-sized profile must still be met
        assert result["within_tolerance"]


def test_same_seed_same_plan(plan):
    assert rec.plan_day(TARGETS, seed=1) == plan


def test_next_day_differs():
    first, second = rec.plan_days(TARGETS, days=2)
    a, b = {i["fdc_id"] for i in items(first)}, {i["fdc_id"] for i in items(second)}
    assert len(a & b) <= 1


@pytest.mark.parametrize("options, banned", [
    (dict(vegetarian=True), r"\b(chicken|beef|pork|turkey|fish|meat|ham|bacon)\b"),
    (dict(no_pork=True), r"\b(pork|ham|bacon|pepperoni|salami|lard)\b"),
    (dict(exclude_terms=["milk", "yogurt", "cheese"]), r"\b(milk|yogurt|cheese)\b"),
])
def test_exclusions_apply_to_names_and_ingredients(options, banned):
    catalog = rec._catalog()
    for seed in range(3):
        for i in items(rec.plan_day(TARGETS, seed=seed, **options)):
            text = i["description"] + " " + str(catalog.at[i["fdc_id"], "ingredients"])
            assert not re.search(banned, text, re.I), text


def test_bad_arguments():
    with pytest.raises(TypeError):
        rec.plan_day(TARGETS, exclude_terms="milk")
    with pytest.raises(ValueError):
        rec.plan_day(TARGETS, n_candidates=0)


def test_similar_foods_respects_exclusions():
    source = int(nf.search_food("sausage pork")["fdc_id"].iloc[0])
    found = rec.similar_foods(source, n=10, same_category=False, no_pork=True)
    assert source not in set(found["fdc_id"])
    assert not found["description"].str.contains(r"\b(?:pork|ham|bacon)\b", case=False).any()


def test_liked_food_bonus_is_accepted():
    liked = int(nf.search_food("banana raw")["fdc_id"].iloc[0])
    assert any(i["fdc_id"] == liked for seed in range(4) for i in items(rec.plan_day(TARGETS, seed=seed, liked_ids=[liked])))


def test_only_allowlisted_foods_and_2_to_4_components():
    catalog = rec._catalog()
    allowed = set(catalog.index[catalog["group"].notna()])
    for seed in range(10):
        for meal in rec.plan_day(TARGETS, seed=seed)["meals"].values():
            ids = [i["fdc_id"] for i in meal["items"]]
            assert set(ids) <= allowed and 2 <= len(ids) <= 4
            groups = [catalog.at[i, "group"] for i in ids]
            assert all(groups.count(g) <= 1 for g in ("protein", "carb", "vegetable"))
    swaps = rec.similar_foods(ids[0], n=10, same_category=False)
    assert set(swaps["fdc_id"]) <= allowed
