"""7-day diet plan generator.

The LLM only CHOOSES foods (from the real `foods` table) and rough amounts.
All calorie maths is done here in code: every day is scaled so it lands on the
user's daily calorie target, and unknown food ids are dropped.
"""
import json
import logging
import random
from typing import Any

from app.allergies import _other_terms, blocked_terms, describe, is_blocked
from app.synonyms import expand_terms, fuzzy_terms

logger = logging.getLogger("fitbite.planner")

MEAL_TYPES = ("breakfast", "lunch", "dinner", "snack")
SOURCE = "fitbite-rag-groq-v1"
MAX_FOODS_IN_PROMPT = 120  # Groq free tier allows ~8000 tokens per minute in total

PLAN_PROMPT = """You are the diet planner of FitBite, a nutrition app used mostly in Egypt.
Build a 7-day meal plan for this user using ONLY the foods in the FOODS list.

Rules:
- Return ONLY one JSON object, nothing else, in exactly this shape:
  {"notes": "1-2 sentences about the plan",
   "days": [{"day_index": 1,
             "meals": [{"meal_type": "breakfast", "title": "short meal name",
                        "items": [{"food_id": 12, "grams": 150}]}]}]}
- Exactly 7 days (day_index 1..7). Every day has the 4 meal types:
  breakfast, lunch, dinner, snack. Each meal has 2 to 5 items.
- food_id MUST be an id from the FOODS list. Never invent a food or an id.
- Aim near the user's daily calories; do not do the arithmetic precisely, the
  app rescales the amounts afterwards. Use realistic portions in grams.
- goal_type "lose": high protein, lots of vegetables, fewer fried/sugary foods.
  "gain": calorie-dense, high protein. "maintain": balanced.
- Vary the foods across the days; prefer foods people in Egypt actually eat.
- Safe, normal portions only. No extreme dieting.
- ALLERGIES: if the user lists allergies, never use a food that contains them, even if it is in FOODS.
- DISLIKES: if the user lists foods they dislike, never use them (they are already removed from FOODS).
- MUST INCLUDE: if the user lists foods they want, use EACH of them in at least 2 different days
  of the week (in sensible meals), using the exact food_id from the MUST INCLUDE list.

FOODS (id | name | kcal/100g | protein | carbs | fats):
"""


def _foods_text(foods: list[dict]) -> str:
    lines = []
    for f in foods:
        lines.append(  # English name only and whole numbers: keeps the prompt small
            f"{f['food_id']} | {f['food_name']} | {f['calories_per_100g']:.0f} | "
            f"{(f.get('protein_per_100g') or 0):.0f} | {(f.get('carbs_per_100g') or 0):.0f} | "
            f"{(f.get('fats_per_100g') or 0):.0f}"
        )
    return "\n".join(lines)


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model output")
    return json.loads(text[start : end + 1])


def _clean(raw: dict, foods_by_id: dict[int, dict], target_kcal: float) -> dict:
    """Keep only valid foods, then scale each day to the calorie target."""
    days_out = []
    seen_days = set()
    for day in raw.get("days", []):
        try:
            idx = int(day["day_index"])
        except (KeyError, TypeError, ValueError):
            continue
        if not 1 <= idx <= 7 or idx in seen_days:
            continue

        meals = []
        for meal in day.get("meals", []):
            mtype = meal.get("meal_type")
            if mtype not in MEAL_TYPES:
                continue
            items = []
            for it in meal.get("items", []):
                try:
                    fid, grams = int(it["food_id"]), float(it["grams"])
                except (KeyError, TypeError, ValueError):
                    continue
                if fid in foods_by_id and grams > 0:
                    items.append({"food_id": fid, "grams": grams})
            if items:
                meals.append({
                    "meal_type": mtype,
                    "title": (str(meal.get("title") or "")[:120] or None),
                    "items": items[:12],
                })
        if not meals:
            continue

        # Calories computed in code, then scale the whole day to the target.
        total = sum(
            foods_by_id[i["food_id"]]["calories_per_100g"] * i["grams"] / 100
            for m in meals for i in m["items"]
        )
        factor = min(max(target_kcal / total, 0.4), 2.5) if total > 0 else 1.0
        for m in meals:
            for i in m["items"]:
                g = round(i["grams"] * factor / 5) * 5      # nearest 5 g
                i["grams"] = float(min(max(g, 5), 1000))

        seen_days.add(idx)
        days_out.append({"day_index": idx, "meals": meals[:8]})

    days_out.sort(key=lambda d: d["day_index"])
    return {"days": days_out}


def _match_foods(foods: list[dict], ids: list[int], other: str) -> tuple[list[dict], list[str]]:
    """Foods picked by id plus foods whose name matches the free-text terms.
    Each typed term is widened with its synonyms (app/synonyms.py), so "دجاج" or "chicken" find
    "صدور فراخ مشوية"; if nothing matches, a typo-tolerant pass is tried before giving up.
    Returns (matched foods, free-text terms that matched nothing)."""
    wanted_ids = {int(i) for i in ids or []}
    matched: dict[int, dict] = {int(f["food_id"]): f for f in foods if int(f["food_id"]) in wanted_ids}
    unmatched: list[str] = []
    names = [f"{f.get('food_name') or ''} {f.get('name_ar') or ''}" for f in foods]
    for term in _other_terms(other):
        variants = expand_terms([term])
        hits = [f for f in foods if is_blocked(f, variants)]
        if not hits:
            close = fuzzy_terms(term, names)
            hits = [f for f in foods if close and is_blocked(f, expand_terms(close))]
        if not hits:
            unmatched.append(term)
        for f in hits:
            matched[int(f["food_id"])] = f
    return list(matched.values()), unmatched


def _default_grams(food: dict) -> float:
    """A portion worth roughly 150 kcal (the day is rescaled to the target afterwards)."""
    kcal = float(food.get("calories_per_100g") or 100)
    return float(min(max(15000 / max(kcal, 1), 10), 200))


def _inject_wanted(raw: dict, wanted: list[dict]) -> None:
    """Safety net: if the model left a wanted food out of the week, add it ourselves
    (to a snack/lunch of days 1, 3, 5) so what the user asked for is always in the plan."""
    days = {int(d["day_index"]): d for d in raw.get("days", []) if isinstance(d, dict) and str(d.get("day_index", "")).isdigit()}
    used: dict[int, set[int]] = {}
    for idx, d in days.items():
        for m in d.get("meals", []):
            for it in m.get("items", []):
                try:
                    used.setdefault(int(it["food_id"]), set()).add(idx)
                except (KeyError, TypeError, ValueError):
                    pass
    slots = [1, 3, 5, 2, 4, 6, 7]
    for food in wanted:
        fid = int(food["food_id"])
        have = used.get(fid, set())
        for idx in [i for i in slots if i in days and i not in have][: max(0, 2 - len(have))]:
            meals = days[idx].setdefault("meals", [])
            target = next((m for m in meals if m.get("meal_type") == "snack"), None) \
                or next((m for m in meals if m.get("meal_type") == "lunch"), None) \
                or (meals[0] if meals else None)
            if target is None:
                continue
            target.setdefault("items", []).append({"food_id": fid, "grams": _default_grams(food)})


def build_plan(llm, profile: dict, goal: dict, foods: list[dict], allergies: dict | None = None,
               preferences: dict | None = None, attempts: int = 2) -> dict[str, Any]:
    allergies = allergies or {"allergens": [], "other": ""}
    prefs = preferences or {}
    terms = blocked_terms(allergies["allergens"], allergies["other"])
    all_foods = foods
    if terms:  # hard filter: allergen foods are never even shown to the model
        foods = [f for f in foods if not is_blocked(f, terms)]

    # Dislikes: removed from the list the model sees (same hard filter as allergies).
    disliked, _ = _match_foods(foods, prefs.get("disliked_ids"), prefs.get("disliked_other", ""))
    disliked_ids = {int(f["food_id"]) for f in disliked}
    if disliked_ids:
        foods = [f for f in foods if int(f["food_id"]) not in disliked_ids]

    # Wants: looked up in the SAFE list only. A wanted food that is an allergen or is
    # disliked is not added; it is reported back so the app can tell the user.
    wanted, unmatched = _match_foods(foods, prefs.get("liked_ids"), prefs.get("liked_other", ""))
    wanted_ids = {int(f["food_id"]) for f in wanted}
    wanted_all, _ = _match_foods(all_foods, prefs.get("liked_ids"), prefs.get("liked_other", ""))
    skipped = [f["food_name"] for f in wanted_all if int(f["food_id"]) not in wanted_ids]

    if len(foods) < 10:
        raise ValueError("Too few safe foods in the foods table to build a plan.")
    rest = [f for f in foods if int(f["food_id"]) not in wanted_ids]
    room = max(MAX_FOODS_IN_PROMPT - len(wanted), 10)
    if len(rest) > room:  # a different random subset each time = more variety
        rest = random.sample(rest, room)
    foods = wanted + rest  # wanted foods are always in the list the model sees

    foods_by_id = {int(f["food_id"]): f for f in foods}
    target = float(goal["daily_calories"])
    user_block = (
        "USER:\n" + json.dumps({"profile": profile, "goal": goal}, ensure_ascii=False)
        + (f"\nALLERGIES (must avoid): {describe(allergies['allergens'], allergies['other'])}" if terms else "")
        + (f"\nDISLIKED foods (never use): {', '.join(f['food_name'] for f in disliked)}" if disliked else "")
        + ("\nMUST INCLUDE (food_id | name): " + "; ".join(f"{f['food_id']} | {f['food_name']}" for f in wanted)
           if wanted else "")
        + f"\nDaily calories target: {target:.0f} kcal."
    )
    messages = [
        {"role": "system", "content": PLAN_PROMPT + _foods_text(foods)},
        {"role": "user", "content": user_block},
    ]

    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            text = llm.generate(messages=messages, temperature=0.4, json_mode=True, max_tokens=4500)
            raw = _extract_json(text)
            if wanted:
                _inject_wanted(raw, wanted)
            cleaned = _clean(raw, foods_by_id, target)
            if len(cleaned["days"]) == 7:
                notes = str(raw.get("notes") or "").strip()[:1000] or None
                return {"source": SOURCE, "notes": notes, "days": cleaned["days"],
                        "unmatched": unmatched, "skipped": skipped}
            raise ValueError(f"model returned {len(cleaned['days'])} usable days instead of 7")
        except Exception as error:
            if getattr(error, "status_code", None) in (413, 429):
                raise  # rate limit: retrying immediately would only use more of the quota
            last_error = error
            logger.warning("Plan attempt %d/%d failed: %s", attempt, attempts, error)

    raise RuntimeError(f"Could not build a valid plan: {last_error}")
