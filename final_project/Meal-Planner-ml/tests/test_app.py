import html, json, re
import pytest
import app as web
import dishes, units
from nutrifit import DATA, load_foods

PROFILE = {"sex": "male", "weight": "80", "height": "178", "age": "30", "activity": "moderate", "goal": "maintain"}

@pytest.fixture
def client():
    return web.app.test_client()

def post(client, **extra):
    return client.post("/", data={**PROFILE, **extra})

def hidden(page, name):
    return json.loads(html.unescape(re.search(rf'name="{name}" value="([^"]*)"', page).group(1)))

def test_empty_state(client):
    page = client.get("/").get_data(as_text=True)
    assert 'dir="rtl"' in page and "لا توجد خطة بعد" in page

def test_full_day_plan_and_remembered_values(client):
    page = post(client).get_data(as_text=True)
    assert all(web.MEALS[m] in page for m in ("breakfast", "lunch", "dinner", "snacks"))
    assert set(hidden(page, "state")) == {"breakfast", "lunch", "dinner", "snacks"}
    assert 'value="178"' in client.get("/").get_data(as_text=True)

@pytest.mark.parametrize("extra, message", [({"weight": "45", "goal": "lose"}, "أقل من 18.5"), ({"age": "12"}, "تأكد من البيانات")])
def test_arabic_errors_and_no_plan(client, extra, message):
    page = post(client, **extra).get_data(as_text=True)
    assert message in page and 'name="state"' not in page

def test_swap_and_not_this(client):
    page = post(client).get_data(as_text=True)
    state = hidden(page, "state")
    carry = {"state": json.dumps(state), "excluded": "[]"}
    swapped = hidden(post(client, action="swap:lunch:0", **carry).get_data(as_text=True), "state")
    assert swapped["lunch"][0][0] != state["lunch"][0][0]
    assert swapped["lunch"][1:] == state["lunch"][1:] and swapped["breakfast"] == state["breakfast"]
    page = post(client, action="not:dinner:0", **carry).get_data(as_text=True)
    new = hidden(page, "state")
    banned = state["dinner"][0][0]
    assert new["breakfast"] == state["breakfast"] and new["lunch"] == state["lunch"]
    assert banned in hidden(page, "excluded")
    assert banned not in [i for m in ("dinner", "snacks") for i, _ in new[m]]

def test_pdf_and_tampered_state(client):
    state = hidden(post(client).get_data(as_text=True), "state")
    response = post(client, action="pdf", state=json.dumps(state))
    assert response.mimetype == "application/pdf" and response.data.startswith(b"%PDF")
    state["lunch"][0][1] = 5000
    assert "غير صالحة" in post(client, action="pdf", state=json.dumps(state)).get_data(as_text=True)
    assert "غير صالح" in post(client, action="swap:lunch:99", state="{}").get_data(as_text=True)

def test_dish_values_match_recipes():
    saved = json.loads((DATA.parent / "dishes.json").read_text(encoding="utf-8"))
    assert saved == dishes.build() and 10 <= len(saved) <= 15
    foods = load_foods().set_index("description")
    for d in saved:
        kcal = sum(foods.at[n, "kcal"] * g for n, g in d["recipe_g"].items()) / sum(d["recipe_g"].values())
        assert d["per_100g"]["kcal"] == pytest.approx(kcal, abs=0.01)
        assert d["label"] == "calculated from recipe"
    with pytest.raises(LookupError):
        dishes.compute({"Flour": 100})

def test_units():
    foods = load_foods().set_index("description")
    egg = int(foods.at["Egg, whole, boiled or poached", "fdc_id"])
    assert units.label(egg, 100) == "2 × بيضة (100 جم)"
    assert all(u["source"].startswith("USDA FNDDS portion") and u["grams"] > 0 for u in units.table().values())

@pytest.mark.parametrize("box", list(web.EXCLUSIONS))
def test_each_exclusion_box_gives_a_plan(client, box):
    assert 'name="state"' in post(client, ex=box).get_data(as_text=True)

def test_extra_snack_box(client):
    page = post(client, weight="105", height="180", age="55", activity="very_active", goal="gain", extra="1")
    assert "extra_snack" in hidden(page.get_data(as_text=True), "state")
