"""Meal photo -> dish guess (food_model/) -> the assistant asks what is unclear -> user confirms.
Nothing is saved here: the confirmed items go through POST /api/meals/items."""
import io, json, logging, sys
from pathlib import Path

from ai import _get_agent, synonym_food_search

sys.path.insert(0, str(Path(__file__).resolve().parent / "food_model"))
from inference import get_model_bundle, predict_image  # TensorFlow loads on first photo

log = logging.getLogger("fitbite.vision")
MEALS = ["breakfast", "lunch", "dinner", "snack"]
# model label -> names to look for in the foods table
SEARCH = {"Fattah": ["فتة"], "Fool": ["فول مدمس", "Foul medames"], "Hawawshy": ["حواوشي", "Hawawshi"],
          "Koshari": ["كشري", "Koshari"], "Kunafa": ["كنافة", "Kunafa"], "Mahshy El Kosa": ["محشي كوسة", "محشي"],
          "Ptata": ["بطاطا مشوية", "Sweet potato"], "Taameya": ["طعمية", "Ta'meya"], "Umm Ali": ["أم علي", "Umm Ali"]}


def _matches(label: str, foods: list) -> list:
    # exact name containment only for the dish itself: fuzzy hits could log the wrong food
    names = [n.lower() for n in SEARCH[label]]
    return [f for f in foods if any(n in f"{f['food_name']} {f.get('name_ar') or ''}".lower() for n in names)][:5]


def analyse(payload: bytes, foods: list, lang: str) -> dict:
    r = predict_image(io.BytesIO(payload), bundle=get_model_bundle())
    meta = get_model_bundle()["class_metadata"]
    unsure = r["recognition"]["review_status"] != "model_prediction"
    candidates = []
    for p in r["recognition"]["top_predictions"]:
        label = p["model_label"]
        extras = []
        for name in meta[label].get("optional_ingredients", []):
            hit = synonym_food_search(name, foods, 1)
            if hit:
                extras.append(hit[0])
        candidates.append({"label": label, "name_ar": p["name_ar"], "name_en": p["name_en"],
                           "confidence": p["confidence_percent"], "foods": _matches(label, foods),
                           "extras": extras})
    return {"unsure": unsure, "candidates": candidates, "question": _question(candidates, unsure, lang)}


def _question(c: list, unsure: bool, lang: str) -> str:
    ar = lang == "ar"
    name = c[0]["name_ar" if ar else "name_en"]
    fallback = (f"شكلها {name}{' بس مش متأكد' if unsure else ''}. أكلت قد إيه بالجرام؟ وفي أي وجبة؟ وفي إضافات؟"
                if ar else f"This looks like {name}{', but I am not sure' if unsure else ''}. "
                           "How many grams, which meal, and any add-ons?")
    try:
        prompt = (f"You are a nutrition assistant. A photo model guessed: {name} "
                  f"(confidence {c[0]['confidence']}%, {'LOW' if unsure else 'ok'}). "
                  "Ask one short friendly question about what a photo cannot tell: portion in grams, which meal, "
                  f"add-ons{', and whether the dish is correct' if unsure else ''}. No calories. "
                  f"Write in {'Egyptian Arabic' if ar else 'English'}.")
        return _get_agent().llm.generate([{"role": "user", "content": prompt}], max_tokens=400) or fallback
    except Exception:
        log.exception("Question generation failed")
        return fallback


def parse_answer(message: str) -> dict:
    """Free-text answer -> {"grams": number|null, "meal_type": str|null}."""
    out = _get_agent().llm.generate([
        {"role": "system", "content": 'Extract from the user\'s text (Arabic or English) as JSON: '
         '{"grams": number or null, "meal_type": "breakfast"|"lunch"|"dinner"|"snack"|null}. '
         "Only use what is stated; never guess grams."},
        {"role": "user", "content": message}], temperature=0, json_mode=True, max_tokens=300)
    d = json.loads(out)
    g, m = d.get("grams"), d.get("meal_type")
    return {"grams": g if isinstance(g, (int, float)) and 0 < g <= 3000 else None,
            "meal_type": m if m in MEALS else None}
