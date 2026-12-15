import math

import pytest

import nutrifit as nf


def test_bmr_matches_hand_calculation():
    assert nf.bmr(80, 180, 30, "male") == pytest.approx(10 * 80 + 6.25 * 180 - 5 * 30 + 5)
    assert nf.bmr(60, 165, 25, "female") == pytest.approx(600 + 1031.25 - 125 - 161)


@pytest.mark.parametrize("args", [(80, 180, 17, "male"), (80, 180, 81, "male"), (10, 180, 30, "male"),
                                  (80, 1.8, 30, "male"), (math.nan, 180, 30, "male"), (80, 180, 30, "x")])
def test_bmr_rejects_out_of_range(args):
    with pytest.raises(ValueError):
        nf.bmr(*args)


def test_tdee():
    assert nf.tdee(1500, "moderate") == pytest.approx(2325)
    with pytest.raises(ValueError):
        nf.tdee(1500, "extreme")


def test_no_deficit_below_bmi_18_5():
    assert nf.bmi(50, 170) < 18.5
    assert nf.target_kcal(1900, "lose", 50, 170, "female") == 1900
    result = nf.daily_targets(50, 170, 25, "female", "light", "lose")
    assert result["goal_used"] == "maintain" and result["kcal"] == result["tdee"] and result["notes"]


def test_deficit_guard_at_every_height():
    for height in range(130, 221, 5):
        weight = max(30, 18.49 * (height / 100) ** 2)
        if nf.bmi(weight, height) < 18.5:
            assert nf.target_kcal(2000, "lose", weight, height, "male") >= 2000


def test_deficit_cap_floor_and_surplus():
    assert nf.target_kcal(3000, "lose", 90, 180, "male") == 2500
    assert nf.target_kcal(2000, "lose", 90, 180, "male") == 1600  # 20% cap
    assert nf.target_kcal(1400, "lose", 60, 160, "female") == 1200  # floor
    assert nf.target_kcal(1100, "lose", 50, 150, "female") == 1100  # floor never exceeds TDEE
    assert nf.target_kcal(2000, "gain", 70, 175, "male") == 2300


def test_macros_add_up_and_use_reference_weight():
    m = nf.macro_targets(2200, 70, 175, "maintain")
    assert 4 * m["protein_g"] + 4 * m["carbs_g"] + 9 * m["fat_g"] == pytest.approx(2200)
    assert m["protein_g"] == pytest.approx(1.6 * 70)
    heavy = nf.macro_targets(2500, 130, 175, "maintain")
    assert heavy["protein_g"] == pytest.approx(1.6 * 25 * 1.75 ** 2)


def test_search_and_meal_total():
    found = nf.search_food("milk whole", limit=5)
    assert 0 < len(found) <= 5
    assert all("milk" in d.lower() and "whole" in d.lower() for d in found["description"])
    assert nf.search_food("zzzznotfood").empty and nf.search_food("  ").empty
    row = found.iloc[0]
    total = nf.meal_total([(int(row["fdc_id"]), 200)])
    assert total["kcal"] == pytest.approx(2 * row["kcal"])
    with pytest.raises(KeyError):
        nf.meal_total([(1, 100)])
    with pytest.raises(ValueError):
        nf.meal_total([(int(row["fdc_id"]), -5)])


def test_high_protein_foods():
    top = nf.high_protein_foods(n=10, min_protein_g=20)
    assert len(top) == 10 and (top["protein_g"] >= 20).all()
    assert top["protein_per_100kcal"].is_monotonic_decreasing
