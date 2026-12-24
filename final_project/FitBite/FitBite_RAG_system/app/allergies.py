"""Allergy handling shared by the diet planner and the chat assistant.

Allergen keys must match backend/main.py (ALLERGEN_KEYS) and the frontend.
Foods are matched by NAME (English + Arabic). That is a safety net on top of the
instructions given to the LLM, not a guarantee: the foods table has no ingredient data.
"""
import re

from app.synonyms import expand_terms, normalize

ALLERGENS = {
    "peanuts": ("Peanuts", ["peanut", "فول سوداني", "سوداني"]),
    "tree_nuts": ("Tree nuts", ["almond", "walnut", "hazelnut", "cashew", "pistachio", "pecan", "macadamia",
                                "mixed nuts", "لوز", "عين جمل", "بندق", "كاجو", "فستق", "بيكان", "مكسرات"]),
    "milk": ("Milk / dairy", ["milk", "yogurt", "yoghurt", "cheese", "butter", "cream", "ghee", "labneh", "whey",
                              "kefir", "لبن", "زبادي", "جبن", "زبدة", "قشطة", "قشدة", "سمن", "لبنة", "رايب", "حليب"]),
    "eggs": ("Eggs", ["egg", "mayonnaise", "بيض", "مايونيز"]),
    "gluten": ("Gluten / wheat", ["bread", "wheat", "pasta", "macaroni", "flour", "toast", "couscous", "barley",
                                  "oat", "koshari", "freekeh", "bulgur", "pie", "cake", "biscuit", "cracker",
                                  "cereal", "عيش", "خبز", "مكرونة", "قمح", "شوفان", "كشري", "فريك", "برغل",
                                  "دقيق", "توست", "بسكويت", "كيك", "فطير", "شعرية", "رقاق"]),
    "fish": ("Fish", ["fish", "tuna", "salmon", "sardine", "tilapia", "mackerel", "anchovy", "cod",
                      "سمك", "تونة", "سلمون", "سردين", "بلطي", "ماكريل", "بوري"]),
    "shellfish": ("Shellfish", ["shrimp", "prawn", "crab", "lobster", "calamari", "squid", "mussel", "clam",
                                "oyster", "جمبري", "كابوريا", "استاكوزا", "كاليماري", "سبيط", "بلح البحر"]),
    "soy": ("Soy", ["soy", "tofu", "edamame", "صويا", "توفو"]),
    "sesame": ("Sesame", ["sesame", "tahini", "halva", "halawa", "سمسم", "طحينة", "حلاوة"]),
}


def _other_terms(other: str) -> list[str]:
    parts = re.split(r"[,\u060c;\n]+", other or "")
    return [p.strip().lower() for p in parts if len(p.strip()) >= 3]


def blocked_terms(allergens: list[str], other: str = "") -> list[str]:
    terms: list[str] = []
    for key in allergens or []:
        if key in ALLERGENS:
            terms += [t.lower() for t in ALLERGENS[key][1]]
    return terms + expand_terms(_other_terms(other))  # "other" is free text: add its synonyms


def describe(allergens: list[str], other: str = "") -> str:
    """Human readable list for prompts, e.g. 'Peanuts, Milk / dairy, kiwi'."""
    names = [ALLERGENS[k][0] for k in (allergens or []) if k in ALLERGENS]
    names += [t for t in re.split(r"[,\u060c;\n]+", other or "") if t.strip()]
    return ", ".join(n.strip() for n in names)


# Words that contain a term but are NOT that food: shown only to terms that are not the exact key.
# "egg" must not hit eggplant, "بيض" must not hit "بيضاء" (white), "فول" (fava) must not hit peanuts/soy.
_NOT_THE_SAME = {
    "egg": ("eggplant",),
    "بيض": ("بيضاء",),
    "فول": ("فول سوداني", "فول صويا"),
}


def _matches(term: str, name: str) -> bool:
    """Match at the START of a word, so Arabic "بيض" (egg) does not hit "أبيض" (white).
    Endings are free (plural, "milkshake", "الجبنة"). Arabic may carry the "ال" prefix.
    Both sides are normalised first (أ/إ/آ = ا, ة = ه, ى = ي), so spelling variants still match."""
    term = normalize(term)
    if not term:
        return False
    if term.isascii():
        return re.search(r"\b" + re.escape(term), name) is not None
    # optional Arabic prefixes: ال / بال / وال / لل... and a lone و ب ل ك ف ("بالطحينة", "والجبنة")
    return re.search(r"(?<![\u0600-\u06FF])(?:[وبلكف]?ال|[وبلكف])?" + re.escape(term), name) is not None


def is_blocked(food: dict, terms: list[str]) -> bool:
    name = normalize(f"{food.get('food_name') or ''} {food.get('name_ar') or ''}")
    for t in terms:
        nt = normalize(t)
        haystack = name
        for phrase in _NOT_THE_SAME.get(nt, ()):  # hide look-alike words from this term only
            haystack = haystack.replace(normalize(phrase), " ")
        if _matches(nt, haystack):
            return True
    return False
