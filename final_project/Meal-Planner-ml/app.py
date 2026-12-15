"""Arabic web page for the Egyptian day planner. No JavaScript. Run: python app.py"""
import io, json, random
from flask import Flask, render_template, request, send_file, make_response
from fpdf import FPDF

import egyptian as eg
import nutrifit, recommender as rec, units

app = Flask(__name__)
MEALS = {"breakfast": "الفطار", "lunch": "الغدا", "dinner": "العشا", "snacks": "سناك", "extra_snack": "سناك إضافي"}
NUTRIENTS = {"kcal": "السعرات", "protein_g": "البروتين (جم)", "fat_g": "الدهون (جم)", "carbs_g": "الكربوهيدرات (جم)"}
ACTIVITY = {"sedentary": "قليل الحركة", "light": "نشاط خفيف", "moderate": "نشاط متوسط", "active": "نشيط", "very_active": "نشيط جداً"}
GOALS = {"lose": "تخسيس", "maintain": "ثبات الوزن", "gain": "زيادة الوزن"}
# Checkboxes only: free text in Arabic would silently match nothing in the English food names.
EXCLUSIONS = {"vegetarian": ("نباتي", []), "no_pork": ("بدون خنزير", []), "dairy": ("بدون ألبان", ["milk", "yogurt", "cheese", "buttermilk", "butter"]),
              "egg": ("بدون بيض", ["egg"]), "fish": ("بدون سمك", ["fish"]), "gluten": ("بدون خبز ومكرونة", ["bread", "pasta", "wheat", "falafel"])}
SUBSTITUTE_AR = {"Bread, pita, whole wheat": "بديل: عيش بيتا بدل العيش البلدي", "Cheese, Feta": "بديل: جبنة فيتا بدل الجبنة البيضاء المصرية",
                 "Falafel": "بديل: فلافل حمص (USDA) بدل طعمية الفول", "Fava beans, cooked": "تقريبي: فول مطبوخ بدون ليمون أو كمون"}
DISCLAIMER = "كل الأرقام تقديرية وليست نصيحة طبية أو غذائية. استشر طبيباً أو أخصائي تغذية قبل تغيير نظامك، خاصة مع الحمل أو الرضاعة أو أي مرض. خيارات الاستبعاد ليست فلتر حساسية."
DEFAULTS = {"sex": "female", "weight": "", "height": "", "age": "", "activity": "light", "goal": "maintain", "ex": [], "extra": ""}

class UserError(ValueError):
    pass

def read_profile(form) -> dict:
    profile = {k: form.get(k, v).strip() for k, v in DEFAULTS.items() if k != "ex"}
    profile["ex"] = [x for x in form.getlist("ex") if x in EXCLUSIONS]
    return profile

def targets_for(p: dict) -> dict:
    try:
        weight, height, age = float(p["weight"]), float(p["height"]), int(p["age"])
        if p["goal"] == "lose" and nutrifit.bmi(weight, height) < 18.5:
            raise UserError("مؤشر كتلة الجسم أقل من 18.5، لذلك لا نضع خطة بعجز سعرات. اختر «ثبات الوزن» وراجع طبيباً.")
        return nutrifit.daily_targets(weight, height, age, p["sex"], p["activity"], p["goal"])
    except UserError:
        raise
    except ValueError:
        raise UserError("تأكد من البيانات: الوزن 30–300 كجم، الطول 120–230 سم، العمر 18–80 سنة.") from None

def options(p, excluded=()):
    terms = [t for x in p["ex"] for t in EXCLUSIONS[x][1]]
    return {"exclude_terms": terms, "vegetarian": "vegetarian" in p["ex"], "no_pork": "no_pork" in p["ex"]}

def pools_for(p, excluded):
    o = options(p)
    return {role: t[rec._allowed(t, o["exclude_terms"], o["vegetarian"], o["no_pork"]) & ~t.index.isin(excluded)]
            for role, t in eg.resolve().items()}

def generate(p, targets, excluded=(), seed=0) -> dict:
    """State: {meal: [[fdc_id, grams], ...]}."""
    pools = pools_for(p, excluded)
    try:
        plan = rec.plan_day(targets, seed=seed, pools=pools, templates=eg.TEMPLATES, skippable=eg.SKIPPABLE, cluster_penalty=0.0)
    except ValueError:
        raise UserError("الاستبعادات لم تترك طعاماً كافياً لإحدى الوجبات.") from None
    return {name: [[i["fdc_id"], i["grams"]] for i in meal["items"]] for name, meal in plan["meals"].items()}

def add_extra(p, targets, state, excluded):
    state.pop("extra_snack", None)
    total = nutrifit.meal_total([tuple(x) for items in state.values() for x in items])
    if p["extra"] and total["kcal"] < targets["kcal"] * (1 + eg.EXTRA_SNACK_TRIGGER_PCT / 100):
        snack = eg._best_extra_snack(total, targets, pools_for(p, excluded))
        if snack:
            state["extra_snack"] = [[i["fdc_id"], i["grams"]] for i in snack["items"]]

def check_state(state: dict) -> dict:
    """The page posts the plan back, so reject anything the planner could not have produced."""
    catalog = rec._catalog()
    known = {int(i) for t in eg.resolve().values() for i in t.index}
    if not set(eg.TEMPLATES) <= set(state) <= set(MEALS):
        raise UserError("الخطة غير صالحة، ابدأ من جديد.")
    for items in state.values():
        for fdc_id, grams in items:
            if fdc_id not in known or not catalog.at[fdc_id, "min_g"] <= grams <= catalog.at[fdc_id, "max_g"]:
                raise UserError("الخطة غير صالحة، ابدأ من جديد.")
    return {name: state[name] for name in MEALS if name in state}

def swap(p, state, meal, index, excluded):
    """Replace one food with a close one (same role) at similar calories, inside its limits."""
    old_id, old_grams = state[meal][index]
    catalog, pools, o = rec._catalog(), pools_for(p, excluded), options(p)
    roles = eg.EXTRA_SNACK if meal == "extra_snack" else eg.TEMPLATES[meal]
    pool = next((pools[r] for r in roles if old_id in eg.resolve()[r].index), None)
    used = {i for i, _ in state[meal]}
    old_kcal = catalog.at[old_id, "kcal"] * old_grams / 100
    for new_id in rec.similar_foods(old_id, n=len(catalog), same_category=False, **o)["fdc_id"]:
        if pool is None or new_id not in pool.index or new_id in used:
            continue
        row = catalog.loc[new_id]
        grams = min(max(5 * round(old_kcal / row["kcal"] * 20), row["min_g"]), row["max_g"])
        if abs(row["kcal"] * grams / 100 - old_kcal) <= 0.25 * old_kcal:
            state[meal][index] = [int(new_id), int(grams)]
            return
    raise UserError("لا يوجد بديل قريب في السعرات لهذا الطعام.")

def colour(error_pct):
    return "green" if abs(error_pct) <= 5 else "amber" if abs(error_pct) <= 15 else "red"

def view(targets, state) -> dict:
    catalog, cards = rec._catalog(), []
    four = nutrifit.meal_total([tuple(x) for m, items in state.items() if m != "extra_snack" for x in items])
    for name, items in state.items():
        total = nutrifit.meal_total([tuple(x) for x in items])
        goal = targets["kcal"] * rec.MEAL_SHARES[name] if name in rec.MEAL_SHARES else targets["kcal"] - four["kcal"]
        foods = [{"name": catalog.at[i, "name_ar"], "amount": units.label(i, g), "kcal": round(catalog.at[i, "kcal"] * g / 100),
                  "protein": round(catalog.at[i, "protein_g"] * g / 100, 1), "note": SUBSTITUTE_AR.get(catalog.at[i, "description"], "")}
                 for i, g in items]
        cards.append({"key": name, "title": MEALS[name], "foods": foods, "kcal": round(total["kcal"]), "protein": round(total["protein_g"]),
                      "target": round(goal), "pct": min(100, round(100 * total["kcal"] / goal)), "colour": colour(100 * (total["kcal"] / goal - 1))})
    day = nutrifit.meal_total([tuple(x) for items in state.values() for x in items])
    summary = [{"name": label, "planned": round(day[k]), "target": round(targets[k]), "pct": min(100, round(100 * day[k] / targets[k])),
                "gap": round(day[k] - targets[k]), "colour": colour(100 * (day[k] / targets[k] - 1))} for k, label in NUTRIENTS.items()]
    return {"cards": cards, "summary": summary}

def make_pdf(data) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Cairo", "", f"{app.root_path}/static/Cairo.ttf")
    pdf.set_text_shaping(True)
    def line(text, size=11):
        pdf.set_font("Cairo", size=size)
        pdf.multi_cell(0, size * 0.62, text, align="R", new_x="LMARGIN", new_y="NEXT")
    line("خطة اليوم — NutriFit", 18)
    for s in data["summary"]:
        line(f"{s['name']}: {s['planned']} من {s['target']}")
    for card in data["cards"]:
        line(card["title"], 14)
        for f in card["foods"]:
            line(f"{f['name']}: {f['amount']}، {f['kcal']} سعر")
            if f["note"]:
                line(f["note"], 8)
    line(DISCLAIMER, 8)
    return bytes(pdf.output())

@app.route("/", methods=["GET", "POST"])
def index():
    context = {"meals": MEALS, "activity": ACTIVITY, "goals": GOALS, "exclusions": EXCLUSIONS, "disclaimer": DISCLAIMER}
    try:
        saved = json.loads(request.cookies.get("profile", "{}"))
        profile = {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}
    except (ValueError, AttributeError):
        profile = dict(DEFAULTS)
    if request.method == "GET":
        return render_template("index.html", p=profile, plan=None, error=None, **context)
    profile, error, plan, state, excluded = read_profile(request.form), None, None, None, []
    action = request.form.get("action", "new")
    try:
        targets = targets_for(profile)
        if action == "new":
            seed = random.randrange(10**6)
            state = generate(profile, targets, seed=seed)
            add_extra(profile, targets, state, excluded)
        else:
            try:
                excluded = [int(i) for i in json.loads(request.form.get("excluded", "[]"))]
                state = check_state(json.loads(request.form["state"]))
                verb, *rest = action.split(":")
                if verb != "pdf":
                    meal, position = rest[0], int(rest[1])
                    old_id = state[meal][position][0]
            except UserError:
                raise
            except (ValueError, KeyError, IndexError, TypeError):
                state = None
                raise UserError("الطلب غير صالح، ابدأ من جديد.") from None
            if verb == "pdf":
                return send_file(io.BytesIO(make_pdf(view(targets, state))), mimetype="application/pdf",
                                 as_attachment=True, download_name="nutrifit-day.pdf")
            if verb == "swap":
                swap(profile, state, meal, position, excluded)
            elif verb == "not":
                excluded.append(old_id)
                if meal == "extra_snack":
                    add_extra(profile, targets, state, excluded)
                else:  # replan this meal and the ones after it; earlier meals stay
                    fresh = generate(profile, targets, excluded, seed=len(excluded))
                    for name in list(MEALS)[list(MEALS).index(meal):4]:
                        state[name] = fresh[name]
                    add_extra(profile, targets, state, excluded)
    except UserError as problem:
        error = str(problem)
    if state:
        plan = view(targets, state)
    response = make_response(render_template("index.html", p=profile, plan=plan, error=error,
                                             state=json.dumps(state), excluded=json.dumps(excluded), **context))
    response.set_cookie("profile", json.dumps(profile), max_age=30 * 86400, httponly=True, samesite="Lax")
    return response

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
