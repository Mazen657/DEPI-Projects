"""Lets the chat assistant *change* the user's data: "I drank 5 glasses of water",
"I slept 3 hours", "my weight is now 82".

Flow (see ai.chat_reply):
  1. extract_actions()  - one cheap LLM call (JSON mode) that turns the message into actions.
                          It only runs when the message looks related (keyword gate), so ordinary
                          nutrition questions don't pay for an extra call.
  2. main.apply_chat_actions() writes them with the same code the dashboard buttons use.
  3. format_confirmation() builds the reply text (Arabic or English).

To support a new action later: add it to ACTION_RULES + the prompt, apply it in main.py,
and add a line in format_confirmation().
"""
import json
import logging
import re
from datetime import date, timedelta
from typing import Any

logger = logging.getLogger("fitbite.actions")

ARABIC_RE = re.compile(r"[؀-ۿ]")

# Cheap pre-filter: only messages that mention water / sleep / weight go to the LLM.
GATE = re.compile(
    r"(ميه|مية|مياه|ماء|كوب|كباي|كوباي|ازاز|إزاز|زجاج|لتر|water|glass|cup|bottle|litre|liter"
    r"|نمت|نوم|نايم|sleep|slept"
    r"|وزن|كيلو|كجم|kg|weigh)",
    re.I,
)

# type -> (min, max) accepted for the main value
ACTION_RULES = {
    "water": ("amount_ml", 50, 6000),
    "sleep": ("hours", 0, 24),
    "weight": ("kg", 30, 300),
    "water_undo": (None, None, None),
}

EXTRACT_PROMPT = """You extract data-logging commands from a message sent to a nutrition app's chat.
The message may be English or Arabic (Egyptian dialect).

Return ONLY JSON: {"actions": [...], "has_question": true|false}

Each action is one of:
  {"type": "water",  "amount_ml": <number>, "day_offset": 0}   user says they DRANK water (add to the log)
  {"type": "sleep",  "hours": <number>,     "day_offset": 0}   user says how long they SLEPT
  {"type": "weight", "kg": <number>,        "day_offset": 0}   user says their CURRENT body weight
  {"type": "water_undo", "day_offset": 0}                       user asks to remove/undo the last water entry

Rules:
- Only create an action when the user states something that already happened or is the case now
  ("شربت", "نمت", "وزني بقى", "I drank", "I slept", "I weigh"). Questions, advice requests, plans and
  hypotheticals ("how much water should I drink?", "هنام كام ساعة؟", "لو وزني 80") give NO action.
- Convert amounts to millilitres: a glass/cup (كوباية/كوب) = 250 ml, a small bottle (ازازة/إزازة/زجاجة) = 500 ml,
  a big bottle (ازازة كبيرة) = 1500 ml, a liter (لتر) = 1000 ml, half a liter (نص لتر) = 500 ml.
  Multiply by the count: "5 cups" = 1250. If the user gives ml directly, use it.
- Understand Arabic number words: واحد/واحدة 1, اتنين 2, تلات/تلت 3, اربع/أربع 4, خمس/خمسة 5, ست/ستة 6,
  سبع/سبعة 7, تمن/تمانية 8, تسع/تسعة 9, عشر/عشرة 10, "ساعة ونص" = 1.5, "ساعتين" = 2, "نص" = 0.5.
  Also Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩).
- day_offset: 0 = today (default), -1 = yesterday (امبارح / أمس / yesterday), down to -7. Never positive.
- Several things in one message give several actions.
- has_question = true only if the message ALSO asks something that needs a real answer
  (for example "I drank 3 glasses, is that enough?"). Otherwise false.
- If there is nothing to log return {"actions": [], "has_question": false}.
Output JSON only, no explanation."""


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None  # drop NaN


def extract_actions(llm, message: str) -> tuple[list[dict], bool]:
    """Returns (validated actions, has_question). Any failure -> ([], False) so the
    normal question-answering path simply runs instead."""
    if not message or not GATE.search(message):
        return [], False
    try:
        raw = llm.generate(
            messages=[
                {"role": "system", "content": EXTRACT_PROMPT},
                {"role": "user", "content": message},
            ],
            temperature=0,
            json_mode=True,
            max_tokens=300,
        )
        data = json.loads(raw)
    except Exception:
        logger.exception("Action extraction failed")
        return [], False

    actions: list[dict] = []
    seen: set[tuple] = set()
    for a in (data.get("actions") or [])[:5]:
        if not isinstance(a, dict) or a.get("type") not in ACTION_RULES:
            continue
        kind = a["type"]
        key, lo, hi = ACTION_RULES[kind]
        off = _num(a.get("day_offset")) or 0
        off = max(-7, min(0, int(off)))
        clean: dict[str, Any] = {"type": kind, "day_offset": off}
        if key:
            val = _num(a.get(key))
            if val is None or not (lo <= val <= hi):
                continue
            clean[key] = round(val, 2)
        sig = (kind, off, clean.get(key) if key else None)
        if sig in seen:
            continue
        seen.add(sig)
        actions.append(clean)
    return actions, bool(data.get("has_question")) and bool(actions)


# ---------------------------------------------------------------------------
# Reply text
# ---------------------------------------------------------------------------
def _n(x: float) -> str:
    x = float(x)
    return str(int(x)) if x == int(x) else f"{x:.1f}".rstrip("0").rstrip(".")


def _day_label(day: str, today: date, lang: str) -> str:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        return day
    if d == today:
        return "النهارده" if lang == "ar" else "today"
    if d == today - timedelta(days=1):
        return "امبارح" if lang == "ar" else "yesterday"
    return day


def format_confirmation(results: list[dict], lang: str, today: date) -> str:
    lines = []
    for r in results:
        when = _day_label(r.get("day", ""), today, lang)
        if not r.get("ok"):
            what = {"water": "الميه", "sleep": "النوم", "weight": "الوزن", "water_undo": "الميه"}.get(r["type"], "")
            lines.append(f"معرفتش أسجّل {what}: {r.get('error', '')}".strip() if lang == "ar"
                         else f"I couldn't update {r['type'].replace('_', ' ')}: {r.get('error', '')}".strip())
            continue
        t = r["type"]
        if t == "water":
            ml = r["value"]
            tot, goal = r.get("water_ml"), r.get("water_goal_ml")
            if lang == "ar":
                s = f"✅ سجلت {_n(ml)} مل ميه ({_n(ml / 250)} كوباية تقريباً)."
                if tot is not None:
                    s += f" إجمالي {when}: {_n(tot)} من {_n(goal)} مل."
            else:
                s = f"✅ Logged {_n(ml)} ml of water (≈ {_n(ml / 250)} glasses)."
                if tot is not None:
                    s += f" Total {when}: {_n(tot)} of {_n(goal)} ml."
        elif t == "water_undo":
            tot = r.get("water_ml")
            s = ("✅ شلت آخر إضافة ميه." + (f" إجمالي {when}: {_n(tot)} مل." if tot is not None else "")) if lang == "ar" \
                else "✅ Removed the last water entry." + (f" Total {when}: {_n(tot)} ml." if tot is not None else "")
        elif t == "sleep":
            h = r["value"]
            unit = "ساعة" if h == 1 else "ساعتين" if h == 2 else "ساعات" if 2 < h <= 10 else "ساعة"
            s = (f"✅ سجلت نومك {when}: ساعتين." if h == 2 else f"✅ سجلت نومك {when}: {_n(h)} {unit}.") if lang == "ar" else f"✅ Logged {_n(h)} h of sleep ({when})."
        else:  # weight
            s = f"✅ حدّثت وزنك لـ {_n(r['value'])} كجم." if lang == "ar" else f"✅ Updated your weight to {_n(r['value'])} kg."
        lines.append(s)
    return "\n".join(lines)