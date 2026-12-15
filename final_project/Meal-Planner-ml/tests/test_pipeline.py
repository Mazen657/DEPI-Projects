"""food_nutrient.csv was not available, so these use SYNTHETIC inputs. They test the code,
not that a build from the real USDA file reproduces the shipped table."""
import pandas as pd
import pytest

import build_data as bd


def synthetic(scheme):
    food = pd.DataFrame({"fdc_id": [1, 2], "data_type": ["survey_fndds_food"] * 2, "description": ["ok", "bad"]})
    values = {1: (10, 5, 20, 165, 2), 2: (0, 0, 0, 200, 0)}  # food 2 disagrees by 200 kcal
    rows = [(f, codes[scheme], v) for f, vals in values.items() for codes, v in zip(bd.NUTRIENTS.values(), vals)]
    return food, pd.DataFrame(rows, columns=["fdc_id", "nutrient_id", "amount"])


@pytest.mark.parametrize("scheme", [0, 1])
def test_both_numbering_schemes_and_filter(scheme):
    out = bd.build_macros(*synthetic(scheme))
    assert list(out.columns) == bd.COLUMNS
    assert out["fdc_id"].tolist() == [1]
    assert out.loc[0, "kcal_diff"] == pytest.approx(0)


def test_unknown_numbering_is_refused():
    food, nutrients = synthetic(0)
    nutrients["nutrient_id"] += 5000
    with pytest.raises(ValueError):
        bd.build_macros(food, nutrients)


def test_round_trip_of_shipped_table():
    """Turn the shipped table back into long form and rebuild it. Circular by design."""
    shipped = pd.read_csv(bd.PROCESSED / "foods_macros.csv")
    long = shipped.melt(id_vars="fdc_id", value_vars=list(bd.NUTRIENTS), var_name="col", value_name="amount")
    long["nutrient_id"] = long["col"].map({c: v[0] for c, v in bd.NUTRIENTS.items()})
    rebuilt = bd.build_macros(pd.read_csv(bd.RAW / "food.csv"), long)
    pd.testing.assert_frame_equal(rebuilt, shipped, check_dtype=False)


def test_shipped_meta_matches_raw_files():
    shipped = pd.read_csv(bd.PROCESSED / "food_meta.csv")
    rebuilt = bd.build_meta(pd.read_csv(bd.PROCESSED / "foods_macros.csv"))
    pd.testing.assert_frame_equal(rebuilt, shipped, check_dtype=False)
