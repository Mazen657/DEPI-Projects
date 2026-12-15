"""Food synonym dictionary (Egyptian Arabic, Modern Standard Arabic, English, Franco-Arabic).

Used so that what the user TYPES finds the right rows of the `foods` table, whatever
word they choose: "دجاج", "فرخة", "chicken" and "ferakh" all reach "صدور فراخ مشوية".

  normalize(text)         lower-case + Arabic spelling normalisation (أ إ آ -> ا, ة -> ه, ى -> ي, no tashkeel)
  expand_terms(terms)     the terms plus every synonym (and, for a category word, its members)
  fuzzy_terms(term, names)  last resort for typos, e.g. "بطاطسس", "chiken"

TO ADD A FOOD: put its names in ONE line of GROUPS (all words that mean the same thing).
TO ADD A CATEGORY ("dairy" -> milk, cheese...): add it to CATEGORIES (one way: the category word
expands to its members, but asking for "cheese" does not expand to all dairy).
Entries are normalised automatically, so write them any way you like.
"""
from __future__ import annotations

import difflib
import re

_TASHKEEL = re.compile(r"[\u064B-\u065F\u0670\u0640]")  # harakat + tatweel
_AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})


def normalize(text: str) -> str:
    text = _TASHKEEL.sub("", (text or "").lower().strip())
    return re.sub(r"\s+", " ", text.translate(_AR_MAP))


def _strip_al(word: str) -> str:
    return word[2:] if word.startswith("ال") and len(word) > 4 else word


# --------------------------------------------------------------------------- #
# Words that mean the same food (both ways)
# --------------------------------------------------------------------------- #
GROUPS: list[list[str]] = [
    # --- meat, poultry, fish ---
    ["فراخ", "دجاج", "فرخة", "فروج", "كتكوت", "بانيه", "chicken", "poultry", "ferakh", "ferakh", "firakh", "frakh", "fera5", "dagag"],
    ["لحمة", "لحم", "لحمه", "بقري", "كندوز", "ستيك", "beef", "meat", "steak", "lahma", "lahm", "7ota"],
    ["ضاني", "خروف", "غنم", "لحم ضاني", "lamb", "mutton", "dani"],
    ["كفتة", "كفته", "كفتا", "كفتة مشوية", "kofta", "kofte", "kufta"],
    ["كبدة", "كبده", "كبد", "liver", "kebda", "kabda"],
    ["سمك", "سمكة", "fish", "samak", "samaka"],
    ["بلطي", "بلطى", "tilapia", "bolti"],
    ["تونة", "تونه", "tuna", "tonaa", "tuna fish"],
    ["جمبري", "جمبرى", "روبيان", "قريدس", "shrimp", "prawn", "prawns", "gambari", "gamberi"],
    ["سردين", "sardine", "sardines"],
    ["سلمون", "سالمون", "salmon"],
    ["كابوريا", "سلطعون", "crab", "kaboria"],
    ["كاليماري", "سبيط", "حبار", "squid", "calamari"],
    ["بيض", "بيضة", "بيضه", "egg", "eggs", "beid", "bid", "bayd"],
    ["مايونيز", "مايونيزا", "mayonnaise", "mayo"],
    # --- starches ---
    ["رز", "ارز", "أرز", "rice", "roz", "ruz", "aroz"],
    ["مكرونة", "مكرونه", "معكرونة", "معكرونه", "باستا", "سباجيتي", "اسباجيتي", "pasta", "macaroni", "spaghetti", "makarona", "makarouna"],
    ["كشري", "كشرى", "koshari", "koshary", "kushari", "kosheri"],
    ["عيش", "خبز", "رغيف", "عيش بلدي", "bread", "baladi", "aish", "eish", "3esh", "3aish"],
    ["توست", "عيش توست", "تُوست", "toast", "sandwich bread"],
    ["شوفان", "اوتس", "أوتس", "oats", "oat", "oatmeal", "shofan"],
    ["بطاطس", "بطاطاس", "بطاطيس", "potato", "potatoes", "batates", "batatis"],
    ["بطاطس مقلية", "بطاطس محمرة", "فرايز", "french fries", "fries", "chips"],
    ["بطاطا", "بطاطا حلوة", "بطاطا مشوية", "sweet potato", "batata"],
    ["شعرية", "شعيريه", "vermicelli"],
    ["فريك", "freekeh", "freek"],
    ["برغل", "burghul", "bulgur"],
    ["كورن فليكس", "سيريال", "cereal", "corn flakes", "cornflakes"],
    # --- legumes ---
    ["فول", "فول مدمس", "فول مدمّس", "foul", "ful", "fool", "fava", "medames", "fava beans"],
    ["طعمية", "طعميه", "فلافل", "falafel", "tameya", "ta'meya", "taameya", "tamia"],
    ["عدس", "lentil", "lentils", "ads", "3ads"],
    ["حمص", "حمّص", "chickpea", "chickpeas", "hummus", "humus", "homos"],
    ["لوبيا", "لوبيه", "cowpeas", "black eyed peas", "lobia"],
    ["فاصوليا", "فاصوليه", "beans", "white beans", "fasolia"],
    ["بسلة", "بسله", "بازلاء", "peas", "green peas", "besella"],
    # --- dairy ---
    ["لبن", "حليب", "milk", "laban", "haleeb"],
    ["زبادي", "زبادى", "يوغورت", "يوجورت", "روب", "yogurt", "yoghurt", "zabadi", "zabady"],
    ["جبنة", "جبنه", "جبن", "cheese", "gebna", "gibna", "gebna beda"],
    ["جبنة بيضاء", "جبنه بيضا", "فيتا", "feta", "white cheese"],
    ["جبنة قريش", "قريش", "cottage cheese", "areesh", "qarish"],
    ["جبنة رومي", "رومي", "roumy", "romy cheese"],
    ["موتزاريلا", "موزاريلا", "mozzarella"],
    ["زبدة", "زبده", "butter", "zebda", "zebdah"],
    ["سمنة", "سمن", "سمنه", "ghee", "samna"],
    ["قشطة", "قشدة", "قشطه", "كريمة", "كريم", "cream", "eshta", "qishta"],
    ["لبنة", "labneh", "labna"],
    ["مكسرات", "mixed nuts", "nuts", "mokassarat"],
    # --- nuts, oils, sweet ---
    ["لوز", "almond", "almonds", "loz"],
    ["جوز", "عين جمل", "walnut", "walnuts", "3en gamal"],
    ["بندق", "hazelnut", "hazelnuts", "bondok"],
    ["كاجو", "cashew", "cashews"],
    ["فستق", "pistachio", "pistachios", "fosto2"],
    ["فول سوداني", "سوداني", "peanut", "peanuts", "sodani", "foul sodani"],
    ["زبدة فول سوداني", "زبدة الفول السوداني", "peanut butter"],
    ["طحينة", "طحينه", "طحينية", "tahini", "tahina", "tehina", "te7ina"],
    ["سمسم", "sesame", "semsem"],
    ["حلاوة", "حلاوه", "حلاوة طحينية", "halva", "halawa", "halawa tahiniya"],
    ["زيت زيتون", "olive oil", "zeit zeitoun", "zeit zaytoon"],
    ["زيت", "oil", "zeit"],
    ["عسل", "عسل نحل", "honey", "asal", "3asal"],
    ["سكر", "sugar", "sokkar", "sukar"],
    ["شوكولاتة", "شوكولاته", "شيكولاتة", "شيكولاته", "chocolate", "choco"],
    ["بسكويت", "بسكوت", "biscuit", "biscuits", "cookie", "cookies"],
    ["كيك", "كعك", "cake"],
    ["جلاش", "فطير", "فطيرة", "pie", "pastry", "feteer", "fiteer"],
    # --- fruit ---
    ["موز", "banana", "bananas", "moz"],
    ["تفاح", "تفاحة", "تفاحه", "apple", "apples", "toffah", "tofah"],
    ["برتقال", "برتقان", "برتقالة", "orange", "oranges", "bortokal", "burtuqal"],
    ["بلح", "تمر", "dates", "date", "balah", "tamr"],
    ["عنب", "grapes", "grape", "enab", "3enab"],
    ["مانجو", "مانجا", "mango", "manga"],
    ["فراولة", "فراوله", "فريز", "strawberry", "strawberries", "farawla"],
    ["بطيخ", "watermelon", "bettikh", "batikh"],
    ["شمام", "كانتالوب", "melon", "cantaloupe", "shamam"],
    ["رمان", "pomegranate", "romman", "rommân"],
    ["تين", "figs", "fig", "teen"],
    ["جوافة", "جوافه", "guava", "gawafa"],
    ["كيوي", "kiwi"],
    ["ليمون", "lemon", "limon", "laymoon"],
    ["خوخ", "peach", "peaches", "khokh"],
    ["كمثرى", "كمتري", "pear", "pears", "kommetra"],
    # --- vegetables ---
    ["خيار", "cucumber", "cucumbers", "khiar", "5yar"],
    ["طماطم", "طماطه", "قوطة", "قوطه", "tomato", "tomatoes", "tamatem", "o3ta", "otta"],
    ["بروكلي", "بروكلى", "broccoli", "brokoli"],
    ["جزر", "carrot", "carrots", "gazar"],
    ["خس", "lettuce", "khass"],
    ["جرجير", "arugula", "rocket", "gargeer"],
    ["سبانخ", "spinach", "sabanekh"],
    ["بصل", "بصلة", "onion", "onions", "basal"],
    ["ثوم", "garlic", "toum"],
    ["فلفل", "pepper", "peppers", "bell pepper", "felfel"],
    ["باذنجان", "بتنجان", "eggplant", "aubergine", "betengan", "bitingan"],
    ["كوسة", "كوسه", "zucchini", "courgette", "kousa"],
    ["قرنبيط", "كرنب", "قنبيط", "cauliflower", "arnabeet"],
    ["ملوخية", "ملوخيه", "molokhia", "mulukhiyah", "jute"],
    ["بامية", "باميه", "okra", "bamia", "bamya"],
    ["سلطة", "سلطه", "salad", "salata"],
    ["مخلل", "مخللات", "pickles", "pickle", "mekhalel", "torshi"],
    ["ذرة", "درة", "corn", "dora"],
    ["زيتون", "olive", "olives", "zaytoon"],
    ["افوكادو", "أفوكادو", "avocado"],
    # --- drinks / misc ---
    ["قهوة", "قهوه", "coffee", "ahwa", "ahwah"],
    ["شاي", "tea", "shai", "chai"],
    ["عصير", "juice", "3aseer", "asir"],
    ["مشروبات غازية", "بيبسي", "كولا", "كوكاكولا", "سفن اب", "soda", "cola", "pepsi", "coke", "soft drink"],
    ["صويا", "فول صويا", "soy", "soya"],
    ["توفو", "tofu"],
    ["ايدامامي", "إدامامي", "edamame"],
    ["شاورما", "shawarma", "shawerma"],
    ["برجر", "همبرجر", "burger", "hamburger"],
    ["بيتزا", "pizza"],
    ["سجق", "سجق بلدي", "sausage", "sausages", "sogo2", "sujuk"],
    ["بسطرمة", "بسطرمه", "pastrami", "basterma"],
    ["تسقية", "مسقعة", "مسقعه", "moussaka", "mosa2a3a"],
    ["محشي", "محاشي", "mahshi", "stuffed vegetables"],
    ["ملوخية", "molokhia"],
]

# --------------------------------------------------------------------------- #
# Category words -> what they mean (one way only)
# --------------------------------------------------------------------------- #
CATEGORIES: dict[str, list[str]] = {
    "ألبان": ["لبن", "زبادي", "جبنة", "زبدة", "قشطة", "لبنة", "سمنة"],
    "منتجات الالبان": ["لبن", "زبادي", "جبنة", "زبدة", "قشطة", "لبنة", "سمنة"],
    "dairy": ["لبن", "زبادي", "جبنة", "زبدة", "قشطة", "لبنة", "سمنة"],
    "لحوم": ["لحمة", "ضاني", "كفتة", "كبدة", "سجق", "بسطرمة", "برجر", "شاورما"],
    "لحوم حمراء": ["لحمة", "ضاني", "كفتة", "كبدة"],
    "red meat": ["لحمة", "ضاني", "كفتة", "كبدة"],
    "طيور": ["فراخ"],
    "مأكولات بحرية": ["سمك", "بلطي", "تونة", "جمبري", "سردين", "سلمون", "كابوريا", "كاليماري"],
    "اسماك": ["سمك", "بلطي", "تونة", "سردين", "سلمون"],
    "سي فود": ["سمك", "بلطي", "تونة", "جمبري", "سردين", "سلمون", "كابوريا", "كاليماري"],
    "seafood": ["سمك", "بلطي", "تونة", "جمبري", "سردين", "سلمون", "كابوريا", "كاليماري"],
    "فاكهة": ["موز", "تفاح", "برتقال", "بلح", "عنب", "مانجو", "فراولة", "بطيخ", "شمام", "رمان", "تين", "جوافة", "كيوي", "خوخ", "كمثرى"],
    "فواكه": ["موز", "تفاح", "برتقال", "بلح", "عنب", "مانجو", "فراولة", "بطيخ", "شمام", "رمان", "تين", "جوافة", "كيوي", "خوخ", "كمثرى"],
    "fruit": ["موز", "تفاح", "برتقال", "بلح", "عنب", "مانجو", "فراولة", "بطيخ", "شمام", "رمان", "تين", "جوافة", "كيوي", "خوخ", "كمثرى"],
    "fruits": ["موز", "تفاح", "برتقال", "بلح", "عنب", "مانجو", "فراولة", "بطيخ", "شمام", "رمان", "تين", "جوافة", "كيوي", "خوخ", "كمثرى"],
    "خضار": ["خيار", "طماطم", "بروكلي", "جزر", "خس", "جرجير", "سبانخ", "فلفل", "باذنجان", "كوسة", "قرنبيط", "ملوخية", "بامية", "سلطة"],
    "خضروات": ["خيار", "طماطم", "بروكلي", "جزر", "خس", "جرجير", "سبانخ", "فلفل", "باذنجان", "كوسة", "قرنبيط", "ملوخية", "بامية", "سلطة"],
    "vegetables": ["خيار", "طماطم", "بروكلي", "جزر", "خس", "جرجير", "سبانخ", "فلفل", "باذنجان", "كوسة", "قرنبيط", "ملوخية", "بامية", "سلطة"],
    "veggies": ["خيار", "طماطم", "بروكلي", "جزر", "خس", "جرجير", "سبانخ", "فلفل", "باذنجان", "كوسة", "قرنبيط", "ملوخية", "بامية", "سلطة"],
    "بقوليات": ["فول", "عدس", "حمص", "لوبيا", "فاصوليا", "بسلة", "طعمية"],
    "legumes": ["فول", "عدس", "حمص", "لوبيا", "فاصوليا", "بسلة", "طعمية"],
    "نشويات": ["رز", "مكرونة", "عيش", "بطاطس", "كشري", "شوفان", "شعرية", "فريك", "برغل"],
    "carbs": ["رز", "مكرونة", "عيش", "بطاطس", "كشري", "شوفان", "شعرية", "فريك", "برغل"],
    "حلويات": ["سكر", "عسل", "شوكولاتة", "بسكويت", "كيك", "حلاوة", "فطير", "بلح"],
    "sweets": ["سكر", "عسل", "شوكولاتة", "بسكويت", "كيك", "حلاوة", "فطير"],
    "dessert": ["سكر", "عسل", "شوكولاتة", "بسكويت", "كيك", "حلاوة", "فطير"],
    "مقليات": ["بطاطس مقلية", "طعمية", "فلافل"],
    "fried": ["بطاطس مقلية", "طعمية", "فلافل"],
    "مكسرات": ["لوز", "جوز", "بندق", "كاجو", "فستق", "فول سوداني", "مكسرات"],
    "nuts": ["لوز", "جوز", "بندق", "كاجو", "فستق", "فول سوداني", "مكسرات"],
    "جبن": ["جبنة", "جبنة بيضاء", "جبنة قريش", "جبنة رومي", "موتزاريلا"],
    "cheese": ["جبنة", "جبنة بيضاء", "جبنة قريش", "جبنة رومي", "موتزاريلا"],
    "مشروبات": ["قهوة", "شاي", "عصير", "مشروبات غازية"],
}

# --------------------------------------------------------------------------- #
# Index (built once)
# --------------------------------------------------------------------------- #
_ALIAS: dict[str, set[str]] = {}
for _g in GROUPS:
    _norm = {normalize(w) for w in _g if w}
    for _w in _norm:
        _ALIAS.setdefault(_w, set()).update(_norm)
_CATS = {normalize(k): [normalize(v) for v in vs] for k, vs in CATEGORIES.items()}


def _lookup(term: str) -> set[str]:
    """All names for one normalised term. The whole phrase is tried first ("فول سوداني" = peanuts,
    not foul); only when the phrase is unknown are its single words tried ("فراخ مشوية" -> فراخ)."""
    def names_for(c: str) -> set[str]:
        found = set(_ALIAS.get(c, set()))
        for member in _CATS.get(c, []):
            found.add(member)
            found |= _ALIAS.get(member, set())
        return found

    for c in (term, _strip_al(term)):
        found = names_for(c)
        if found:
            return found
    found = set()
    words = term.split()
    if len(words) > 1:
        for w in words:
            found |= names_for(_strip_al(w))
    return found


def expand_terms(terms: list[str]) -> list[str]:
    """terms + synonyms. Order kept, duplicates removed. Unknown words pass through unchanged."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in terms or []:
        t = normalize(raw)
        if not t:
            continue
        for x in [t, *sorted(_lookup(t))]:
            if x not in seen:
                seen.add(x)
                out.append(x)
    return out


def fuzzy_terms(term: str, names: list[str], cutoff: float = 0.84) -> list[str]:
    """Typo rescue: words from `names` that look like `term` (needs 4+ letters)."""
    t = _strip_al(normalize(term))
    if len(t) < 4:
        return []
    vocab = {w for n in names for w in re.findall(r"[\w\u0600-\u06FF]+", normalize(n)) if len(w) >= 4}
    vocab |= {w for w in _ALIAS if " " not in w and len(w) >= 4}
    return difflib.get_close_matches(t, sorted(vocab), n=3, cutoff=cutoff)
