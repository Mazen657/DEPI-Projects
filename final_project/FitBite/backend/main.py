import io
import logging
import os
import threading
from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

import bcrypt
import jwt
import psycopg2
import psycopg2.errors
from ai import chat_reply, generate_diet_plan, synonym_food_search, warmup
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from PIL import Image, ImageOps
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, EmailStr, Field, ValidationError, model_validator

load_dotenv()
DATABASE_URL = os.environ["DATABASE_URL"]
JWT_SECRET = os.environ["JWT_SECRET"]

app = FastAPI(title="FitBite Auth")
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("fitbite")


def _raise_if_busy(error: Exception):
    """Groq answers 413/429 when the per-minute token quota is used up."""
    if getattr(error, "status_code", None) in (413, 429):
        raise HTTPException(429, "The AI service is busy. Wait a minute and try again.")


@app.on_event("startup")
def load_assistant():
    threading.Thread(target=warmup, daemon=True).start()  # load the RAG without blocking startup


@contextmanager
def db():
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    try:
        with conn:  # commit on success, rollback on error
            with conn.cursor() as cur:
                yield cur
    finally:
        conn.close()


def make_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=7)
    return jwt.encode({"sub": str(user_id), "exp": exp}, JWT_SECRET, algorithm="HS256")


def current_user_id(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> int:
    if not creds:
        raise HTTPException(401, "Please log in first.")
    try:
        return int(jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])["sub"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session expired. Please log in again.")


class SignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    age: Optional[int] = Field(default=None, ge=10, le=100)
    height: Optional[float] = Field(default=None, ge=100, le=250)  # cm
    gender: Optional[str] = Field(default=None, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


@app.post("/api/auth/signup", status_code=201)
def signup(b: SignupIn):
    pw_hash = bcrypt.hashpw(b.password.encode(), bcrypt.gensalt()).decode()
    try:
        with db() as cur:
            cur.execute(
                """INSERT INTO profiles (name, email, password_hash, age, height, gender)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   RETURNING user_id, name, email""",
                (b.name.strip(), b.email.lower(), pw_hash, b.age, b.height, b.gender),
            )
            user = cur.fetchone()
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(409, "This email already has an account. Try logging in.")
    return {"token": make_token(user["user_id"]), "user": user}


@app.post("/api/auth/login")
def login(b: LoginIn):
    with db() as cur:
        cur.execute(
            "SELECT user_id, name, email, password_hash FROM profiles WHERE lower(email) = %s",
            (b.email.lower(),),
        )
        row = cur.fetchone()
    if not row or not row["password_hash"] or not bcrypt.checkpw(
        b.password.encode(), row["password_hash"].encode()
    ):
        raise HTTPException(401, "Email or password is incorrect.")
    return {
        "token": make_token(row["user_id"]),
        "user": {"user_id": row["user_id"], "name": row["name"], "email": row["email"]},
    }


@app.get("/api/auth/me")
def me(user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            """SELECT user_id, name, email, age, height, gender, activity_level, onboarding_done
               FROM profiles WHERE user_id = %s""",
            (user_id,),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Account not found.")
    return row


# ---------- Onboarding ----------
ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725}
GOAL_DELTA = {"lose": -500, "maintain": 0, "gain": 300}


class OnboardingIn(BaseModel):
    gender: Literal["Male", "Female"]
    age: int = Field(ge=10, le=100)
    height: float = Field(ge=100, le=250)  # cm
    weight: float = Field(ge=30, le=300)  # kg
    activity_level: Literal["sedentary", "light", "moderate", "active"]
    goal_type: Literal["lose", "maintain", "gain"]
    target_weight: Optional[float] = Field(default=None, ge=30, le=300)


def daily_calories(b: OnboardingIn) -> int:
    # Mifflin-St Jeor BMR x activity factor, adjusted for the goal
    bmr = 10 * b.weight + 6.25 * b.height - 5 * b.age + (5 if b.gender == "Male" else -161)
    delta = GOAL_DELTA[b.goal_type] if b.age >= 18 else 0  # no deficit/surplus under 18
    floor = 1500 if b.gender == "Male" else 1200
    return round(max(bmr * ACTIVITY[b.activity_level] + delta, floor))


def resolve_target(b: OnboardingIn) -> float:
    if b.goal_type == "maintain":
        return b.weight
    if b.target_weight is None:
        raise HTTPException(422, "Enter your target weight.")
    if (b.goal_type == "lose") != (b.target_weight < b.weight) or b.target_weight == b.weight:
        raise HTTPException(422, "Target weight doesn’t match your goal.")
    return b.target_weight


def weeks_to_goal(weight, target, goal_type, age):
    # rough: ~7700 kcal per kg of body weight, using the same daily deficit/surplus as the calorie target
    if goal_type == "maintain" or target is None or age is None or age < 18:
        return None
    return max(1, round(abs(float(weight) - float(target)) / (abs(GOAL_DELTA[goal_type]) * 7 / 7700)))


@app.post("/api/onboarding")
def onboarding(b: OnboardingIn, user_id: int = Depends(current_user_id)):
    target = resolve_target(b)
    kcal = daily_calories(b)
    with db() as cur:  # one transaction: all three writes succeed or none do
        cur.execute(
            """UPDATE profiles SET gender=%s, age=%s, height=%s, activity_level=%s, onboarding_done=TRUE
               WHERE user_id=%s""",
            (b.gender, b.age, b.height, b.activity_level, user_id),
        )
        cur.execute(
            "INSERT INTO weight_history (user_id, weight, recorded_at) VALUES (%s, %s, now())",
            (user_id, b.weight),
        )
        cur.execute(
            """INSERT INTO goals (user_id, target_weight, daily_calories, goal_type, created_at)
               VALUES (%s, %s, %s, %s, now())""",
            (user_id, target, kcal, b.goal_type),
        )
    return {"daily_calories": kcal, "target_weight": target}


# ---------- InBody upload (optional) ----------
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
MAX_BYTES = 5 * 1024 * 1024
SIGNATURES = {  # check the real file bytes, not just the extension
    b"\xff\xd8\xff": (".jpg", "image/jpeg"),
    b"\x89PNG": (".png", "image/png"),
    b"%PDF": (".pdf", "application/pdf"),
}


@app.post("/api/inbody", status_code=201)
async def upload_inbody(file: UploadFile = File(...), user_id: int = Depends(current_user_id)):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 5 MB.")
    kind = next((v for sig, v in SIGNATURES.items() if data.startswith(sig)), None)
    if not kind:
        raise HTTPException(400, "Upload a JPG, PNG, or PDF file.")
    ext, ctype = kind
    UPLOAD_DIR.mkdir(exist_ok=True)
    path = UPLOAD_DIR / f"{user_id}_{uuid4().hex}{ext}"
    path.write_bytes(data)
    with db() as cur:
        cur.execute(
            """INSERT INTO inbody_reports (user_id, file_path, original_name, content_type)
               VALUES (%s, %s, %s, %s) RETURNING report_id""",
            (user_id, str(path), Path(file.filename or "inbody").name[:255], ctype),
        )
        return {"report_id": cur.fetchone()["report_id"]}


# ---------- Home: foods, meals, water, sleep, dashboard ----------
MealType = Literal["breakfast", "lunch", "dinner", "snack"]
MEAL_TYPES = ["breakfast", "lunch", "dinner", "snack"]
SLEEP_GOAL_H = 8


class FoodLogIn(BaseModel):
    food_id: int
    grams: float = Field(gt=0, le=3000)
    meal_type: MealType
    day: date


class WaterIn(BaseModel):
    amount_ml: int = Field(ge=50, le=2000)
    day: date


class SleepIn(BaseModel):
    hours: float = Field(ge=0, le=24)
    day: date


@app.get("/api/foods")
def search_foods(q: str = "", user_id: int = Depends(current_user_id)):
    text = q.strip()
    like = f"%{text}%"
    with db() as cur:
        cur.execute(
            """SELECT food_id, food_name, name_ar, calories_per_100g, protein_per_100g,
                      carbs_per_100g, fats_per_100g
               FROM foods WHERE food_name ILIKE %s OR name_ar ILIKE %s
               ORDER BY food_name LIMIT 20""",
            (like, like),
        )
        rows = cur.fetchall()
        if text and len(rows) < 20:
            # also find it by synonym / spelling variant: "دجاج", "chicken" -> "صدور فراخ مشوية"
            cur.execute("""SELECT food_id, food_name, name_ar, calories_per_100g, protein_per_100g,
                                  carbs_per_100g, fats_per_100g FROM foods ORDER BY food_name LIMIT 2000""")
            seen = {r["food_id"] for r in rows}
            rows += [f for f in synonym_food_search(text, cur.fetchall()) if f["food_id"] not in seen]
        return rows[:20]


@app.post("/api/meals/items", status_code=201)
def log_food(b: FoodLogIn, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute("SELECT 1 FROM foods WHERE food_id = %s", (b.food_id,))
        if not cur.fetchone():
            raise HTTPException(404, "Food not found.")
        cur.execute(
            "SELECT meal_id FROM meals WHERE user_id=%s AND meal_date=%s AND meal_type=%s LIMIT 1",
            (user_id, b.day, b.meal_type),
        )
        row = cur.fetchone()
        if row:
            meal_id = row["meal_id"]
        else:
            cur.execute(
                "INSERT INTO meals (user_id, meal_date, meal_type) VALUES (%s,%s,%s) RETURNING meal_id",
                (user_id, b.day, b.meal_type),
            )
            meal_id = cur.fetchone()["meal_id"]
        cur.execute(
            """INSERT INTO meal_items (meal_id, food_id, portion, portion_unit)
               VALUES (%s,%s,%s,'g') RETURNING item_id""",
            (meal_id, b.food_id, b.grams),
        )
        return {"item_id": cur.fetchone()["item_id"]}


@app.delete("/api/meals/items/{item_id}")
def delete_food(item_id: int, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            """DELETE FROM meal_items mi USING meals m
               WHERE mi.item_id=%s AND mi.meal_id=m.meal_id AND m.user_id=%s""",
            (item_id, user_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Item not found.")
    return {"ok": True}


@app.post("/api/water", status_code=201)
def add_water(b: WaterIn, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            "INSERT INTO water_logs (user_id, log_date, amount_ml) VALUES (%s,%s,%s)",
            (user_id, b.day, b.amount_ml),
        )
    return {"ok": True}


@app.delete("/api/water/last")
def undo_water(day: date, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            """DELETE FROM water_logs WHERE log_id = (
                 SELECT log_id FROM water_logs WHERE user_id=%s AND log_date=%s
                 ORDER BY log_id DESC LIMIT 1)""",
            (user_id, day),
        )
    return {"ok": True}


@app.put("/api/sleep")
def save_sleep(b: SleepIn, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            """INSERT INTO sleep_logs (user_id, sleep_date, hours) VALUES (%s,%s,%s)
               ON CONFLICT (user_id, sleep_date) DO UPDATE SET hours = EXCLUDED.hours""",
            (user_id, b.day, b.hours),
        )
    return {"ok": True}


def _f(v, nd=1):
    return round(float(v or 0), nd)


@app.get("/api/dashboard")
def dashboard(day: Optional[date] = None, user_id: int = Depends(current_user_id)):
    day = day or date.today()
    with db() as cur:
        cur.execute(
            """SELECT target_weight, daily_calories, goal_type FROM goals
               WHERE user_id=%s ORDER BY created_at DESC, goal_id DESC LIMIT 1""",
            (user_id,),
        )
        goal = cur.fetchone()
        cur.execute(
            "SELECT weight FROM weight_history WHERE user_id=%s ORDER BY recorded_at DESC, record_id DESC LIMIT 1",
            (user_id,),
        )
        w = cur.fetchone()
        cur.execute(
            """SELECT m.meal_type, mi.item_id, f.food_name, f.name_ar, mi.portion AS grams,
                      f.calories_per_100g * mi.portion / 100 AS calories,
                      f.protein_per_100g * mi.portion / 100 AS protein,
                      f.carbs_per_100g * mi.portion / 100 AS carbs,
                      f.fats_per_100g * mi.portion / 100 AS fats
               FROM meals m JOIN meal_items mi ON mi.meal_id = m.meal_id
                            JOIN foods f ON f.food_id = mi.food_id
               WHERE m.user_id=%s AND m.meal_date=%s AND mi.portion_unit='g'
               ORDER BY mi.item_id""",
            (user_id, day),
        )
        items = cur.fetchall()
        cur.execute(
            """SELECT d::date AS day,
                 COALESCE((SELECT SUM(f.calories_per_100g * mi.portion / 100)
                           FROM meals m JOIN meal_items mi ON mi.meal_id = m.meal_id
                                        JOIN foods f ON f.food_id = mi.food_id
                           WHERE m.user_id=%(u)s AND m.meal_date=d::date AND mi.portion_unit='g'), 0) AS calories,
                 COALESCE((SELECT SUM(amount_ml) FROM water_logs x
                           WHERE x.user_id=%(u)s AND x.log_date=d::date), 0) AS water_ml,
                 (SELECT hours FROM sleep_logs s WHERE s.user_id=%(u)s AND s.sleep_date=d::date) AS sleep_hours
               FROM generate_series(%(d)s::date - 6, %(d)s::date, '1 day') d ORDER BY 1""",
            {"u": user_id, "d": day},
        )
        week = cur.fetchall()
        cur.execute(
            """SELECT recorded_at::date AS day, weight FROM (
                 SELECT * FROM weight_history WHERE user_id=%s ORDER BY recorded_at DESC LIMIT 30) t
               ORDER BY recorded_at""",
            (user_id,),
        )
        weights = cur.fetchall()

    meals = {t: [] for t in MEAL_TYPES}
    totals = {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fats": 0.0}
    for r in items:
        for k in totals:
            totals[k] += float(r[k])
        meals[r["meal_type"]].append({
            "item_id": r["item_id"], "food_name": r["food_name"], "name_ar": r["name_ar"],
            "grams": _f(r["grams"]), "calories": round(float(r["calories"])),
            "protein": _f(r["protein"]), "carbs": _f(r["carbs"]), "fats": _f(r["fats"]),
        })
    weight = _f(w["weight"]) if w else None
    week_out = [{"day": str(r["day"]), "calories": round(float(r["calories"])),
                 "water_ml": int(r["water_ml"]),
                 "sleep_hours": _f(r["sleep_hours"]) if r["sleep_hours"] is not None else None}
                for r in week]
    return {
        "day": str(day),
        "goal": {"daily_calories": goal["daily_calories"], "target_weight": _f(goal["target_weight"]),
                 "goal_type": goal["goal_type"]} if goal else None,
        "weight": weight,
        # rough rule of thumb (~35 ml per kg of body weight), rounded to 50 ml
        "water_goal_ml": round(weight * 35 / 50) * 50 if weight else 2500,
        "sleep_goal_hours": SLEEP_GOAL_H,
        "totals": {k: round(v) if k == "calories" else _f(v) for k, v in totals.items()},
        "water_ml": week_out[-1]["water_ml"],
        "sleep_hours": week_out[-1]["sleep_hours"],
        "meals": meals,
        "week": week_out,
        "weights": [{"day": str(r["day"]), "weight": _f(r["weight"])} for r in weights],
    }


# ---------- Profile: view/edit data + photo ----------
AVATAR_DIR = UPLOAD_DIR / "avatars"
MAX_AVATAR_BYTES = 3 * 1024 * 1024


class ProfileIn(OnboardingIn):
    name: str = Field(min_length=2, max_length=100)


LATEST_WEIGHT = "SELECT weight FROM weight_history WHERE user_id=%s ORDER BY recorded_at DESC, record_id DESC LIMIT 1"
LATEST_GOAL = """SELECT target_weight, daily_calories, goal_type FROM goals
                 WHERE user_id=%s ORDER BY created_at DESC, goal_id DESC LIMIT 1"""


@app.get("/api/profile")
def get_profile(user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            "SELECT name, email, age, height, gender, activity_level, avatar_path FROM profiles WHERE user_id=%s",
            (user_id,),
        )
        p = cur.fetchone()
        cur.execute(LATEST_WEIGHT, (user_id,))
        w = cur.fetchone()
        cur.execute(LATEST_GOAL, (user_id,))
        g = cur.fetchone()
    if not p:
        raise HTTPException(404, "Account not found.")
    weight = _f(w["weight"]) if w else None
    return {
        "name": p["name"], "email": p["email"], "age": p["age"],
        "height": _f(p["height"]) if p["height"] is not None else None,
        "gender": p["gender"], "activity_level": p["activity_level"], "weight": weight,
        "goal": {"daily_calories": g["daily_calories"], "target_weight": _f(g["target_weight"]),
                 "goal_type": g["goal_type"]} if g else None,
        "has_avatar": bool(p["avatar_path"]),
        "weeks_to_goal": weeks_to_goal(weight, g["target_weight"], g["goal_type"], p["age"]) if g and weight else None,
    }


@app.put("/api/profile")
def update_profile(b: ProfileIn, user_id: int = Depends(current_user_id)):
    target = resolve_target(b)
    kcal = daily_calories(b)
    weight = round(b.weight, 2)
    with db() as cur:
        cur.execute(
            """UPDATE profiles SET name=%s, gender=%s, age=%s, height=%s, activity_level=%s, onboarding_done=TRUE
               WHERE user_id=%s""",
            (b.name.strip(), b.gender, b.age, b.height, b.activity_level, user_id),
        )
        cur.execute(LATEST_WEIGHT, (user_id,))
        w = cur.fetchone()
        if not w or float(w["weight"]) != weight:  # keep weight history only when it actually changed
            cur.execute("INSERT INTO weight_history (user_id, weight, recorded_at) VALUES (%s,%s,now())", (user_id, weight))
        cur.execute(LATEST_GOAL, (user_id,))
        g = cur.fetchone()
        if not g or (g["daily_calories"], float(g["target_weight"]), g["goal_type"]) != (kcal, float(target), b.goal_type):
            cur.execute(
                """INSERT INTO goals (user_id, target_weight, daily_calories, goal_type, created_at)
                   VALUES (%s,%s,%s,%s,now())""",
                (user_id, target, kcal, b.goal_type),
            )
    return {"daily_calories": kcal, "target_weight": float(target),
            "weeks_to_goal": weeks_to_goal(weight, target, b.goal_type, b.age)}


@app.post("/api/profile/avatar")
async def upload_avatar(file: UploadFile = File(...), user_id: int = Depends(current_user_id)):
    data = await file.read(MAX_AVATAR_BYTES + 1)
    if len(data) > MAX_AVATAR_BYTES:
        raise HTTPException(413, "Photo is larger than 3 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ("JPEG", "PNG", "WEBP") or img.width * img.height > 25_000_000:
            raise ValueError
        img = ImageOps.exif_transpose(img).convert("RGBA")  # also drops EXIF/GPS metadata on re-encode
        flat = Image.new("RGB", img.size, "white")
        flat.paste(img, mask=img.split()[3])
        flat = ImageOps.fit(flat, (320, 320))
    except Exception:
        raise HTTPException(400, "Upload a JPG, PNG, or WEBP photo.")
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    path = AVATAR_DIR / f"{user_id}_{uuid4().hex}.jpg"
    flat.save(path, "JPEG", quality=85)
    with db() as cur:
        cur.execute("SELECT avatar_path FROM profiles WHERE user_id=%s", (user_id,))
        old = cur.fetchone()
        cur.execute("UPDATE profiles SET avatar_path=%s WHERE user_id=%s", (str(path), user_id))
    if old and old["avatar_path"]:
        Path(old["avatar_path"]).unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/profile/avatar")
def get_avatar(user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute("SELECT avatar_path FROM profiles WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
    if not row or not row["avatar_path"] or not Path(row["avatar_path"]).is_file():
        raise HTTPException(404, "No photo.")
    return FileResponse(row["avatar_path"], media_type="image/jpeg", headers={"Cache-Control": "private, no-cache"})


@app.delete("/api/profile/avatar")
def delete_avatar(user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute("SELECT avatar_path FROM profiles WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.execute("UPDATE profiles SET avatar_path=NULL WHERE user_id=%s", (user_id,))
    if row and row["avatar_path"]:
        Path(row["avatar_path"]).unlink(missing_ok=True)
    return {"ok": True}


# ---------- Diet plan (produced by the model in ai.py) + chat ----------
class PlanItemIn(BaseModel):
    food_id: int
    grams: float = Field(gt=0, le=3000)


class PlanMealIn(BaseModel):
    meal_type: MealType
    title: Optional[str] = Field(default=None, max_length=120)
    items: list[PlanItemIn] = Field(min_length=1, max_length=12)


class PlanDayIn(BaseModel):
    day_index: int = Field(ge=1, le=7)
    meals: list[PlanMealIn] = Field(min_length=1, max_length=8)


class PlanIn(BaseModel):
    source: str = Field(default="model", max_length=60)
    notes: Optional[str] = Field(default=None, max_length=1000)
    days: list[PlanDayIn] = Field(min_length=1, max_length=7)


class LogPlanMealIn(BaseModel):
    day: date


# ---------- Meal photo ----------
class PhotoAnswerIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)


@app.post("/api/food-photo")
def food_photo(file: UploadFile = File(...), lang: str = "ar", user_id: int = Depends(current_user_id)):
    payload = file.file.read(12 * 1024 * 1024 + 1)
    if len(payload) > 12 * 1024 * 1024:
        raise HTTPException(413, "The image is larger than 12 MB.")
    with db() as cur:
        cur.execute("""SELECT food_id, food_name, name_ar, calories_per_100g, protein_per_100g,
                              carbs_per_100g, fats_per_100g FROM foods ORDER BY food_name LIMIT 2000""")
        foods = cur.fetchall()
    try:
        from food_vision import analyse
        return analyse(payload, foods, lang)
    except ValueError:
        raise HTTPException(400, "Upload a clear JPG, PNG or WEBP photo.")
    except Exception:
        logger.exception("Food photo failed")
        raise HTTPException(502, "Photo recognition is unavailable right now.")


@app.post("/api/food-photo/answer")
def food_photo_answer(b: PhotoAnswerIn, user_id: int = Depends(current_user_id)):
    try:
        from food_vision import parse_answer
        return parse_answer(b.message)
    except Exception as e:
        logger.exception("Photo answer failed")
        _raise_if_busy(e)
        raise HTTPException(502, "The assistant is unavailable right now. Please try again.")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    day: Optional[date] = None  # the user's local "today" (so "yesterday" / "today" are right in Cairo)


def _load_plan(cur, user_id: int):
    cur.execute(
        """SELECT plan_id, daily_calories, goal_type, notes, source, created_at FROM diet_plans
           WHERE user_id=%s AND is_active ORDER BY created_at DESC, plan_id DESC LIMIT 1""",
        (user_id,),
    )
    plan = cur.fetchone()
    if not plan:
        return None
    cur.execute(
        """SELECT pm.day_index, pm.plan_meal_id, pm.meal_type, pm.title, pi.plan_item_id, f.food_id,
                  f.food_name, f.name_ar, pi.grams,
                  f.calories_per_100g * pi.grams / 100 AS calories, f.protein_per_100g * pi.grams / 100 AS protein,
                  f.carbs_per_100g * pi.grams / 100 AS carbs, f.fats_per_100g * pi.grams / 100 AS fats
           FROM diet_plan_meals pm
           LEFT JOIN diet_plan_items pi ON pi.plan_meal_id = pm.plan_meal_id
           LEFT JOIN foods f ON f.food_id = pi.food_id
           WHERE pm.plan_id=%s
           ORDER BY pm.day_index,
                    array_position(ARRAY['breakfast','lunch','dinner','snack']::varchar[], pm.meal_type),
                    pm.plan_meal_id, pi.plan_item_id""",
        (plan["plan_id"],),
    )
    days, meals = {}, {}
    zero = lambda: {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fats": 0.0}
    for r in cur.fetchall():
        day = days.setdefault(r["day_index"], {"day_index": r["day_index"], "meals": [], "_t": zero()})
        meal = meals.get(r["plan_meal_id"])
        if not meal:
            meal = meals[r["plan_meal_id"]] = {"plan_meal_id": r["plan_meal_id"], "meal_type": r["meal_type"],
                                               "title": r["title"], "items": [], "_t": zero()}
            day["meals"].append(meal)
        if r["plan_item_id"] is None:
            continue
        meal["items"].append({"plan_item_id": r["plan_item_id"], "food_id": r["food_id"], "food_name": r["food_name"],
                              "name_ar": r["name_ar"], "grams": _f(r["grams"]), "calories": round(float(r["calories"])),
                              "protein": _f(r["protein"]), "carbs": _f(r["carbs"]), "fats": _f(r["fats"])})
        for k in meal["_t"]:
            meal["_t"][k] += float(r[k])
            day["_t"][k] += float(r[k])
    fmt = lambda t: {k: round(v) if k == "calories" else round(v, 1) for k, v in t.items()}
    out_days = []
    for d in sorted(days):
        day = days[d]
        for m in day["meals"]:
            m["totals"] = fmt(m.pop("_t"))
        day["totals"] = fmt(day.pop("_t"))
        out_days.append(day)
    return {"plan_id": plan["plan_id"], "daily_calories": plan["daily_calories"], "goal_type": plan["goal_type"],
            "notes": plan["notes"], "source": plan["source"], "created_at": plan["created_at"].isoformat(),
            "days": out_days}


@app.get("/api/diet-plan")
def get_diet_plan(user_id: int = Depends(current_user_id)):
    with db() as cur:
        return {"plan": _load_plan(cur, user_id)}


class GenerateIn(BaseModel):
    """Answers to the questions asked right before a plan is built.
    allergens=None means "allergies not asked / not changed" (the saved ones are used)."""
    allergens: Optional[list[Literal["peanuts", "tree_nuts", "milk", "eggs", "gluten", "fish", "shellfish", "soy", "sesame"]]] = Field(
        default=None, max_length=9)
    allergies_other: Optional[str] = Field(default=None, max_length=300)
    disliked_food_ids: list[int] = Field(default_factory=list, max_length=40)
    disliked_other: str = Field(default="", max_length=300)
    liked_food_ids: list[int] = Field(default_factory=list, max_length=40)
    liked_other: str = Field(default="", max_length=300)


def _food_chips(cur, ids: list[int]) -> list:
    if not ids:
        return []
    cur.execute("SELECT food_id, food_name, name_ar FROM foods WHERE food_id = ANY(%s) ORDER BY food_name", (ids,))
    return cur.fetchall()


@app.get("/api/diet-plan/questions")
def plan_questions(user_id: int = Depends(current_user_id)):
    """What the app must ask before building a plan: the allergy question is only asked while
    the user has never answered it (no row in user_allergies); likes/dislikes come back pre-filled."""
    with db() as cur:
        cur.execute("SELECT allergens, other_text FROM user_allergies WHERE user_id=%s", (user_id,))
        a = cur.fetchone()
        cur.execute("""SELECT disliked_ids, disliked_other, liked_ids, liked_other
                       FROM user_food_preferences WHERE user_id=%s""", (user_id,))
        p = cur.fetchone()
        dis, lik = list(p["disliked_ids"]) if p else [], list(p["liked_ids"]) if p else []
        return {
            "allergies_answered": a is not None,
            "allergies": {"allergens": list(a["allergens"]) if a else [], "other": a["other_text"] if a else ""},
            "disliked_foods": _food_chips(cur, dis), "disliked_other": p["disliked_other"] if p else "",
            "liked_foods": _food_chips(cur, lik), "liked_other": p["liked_other"] if p else "",
        }


def _save_plan_answers(user_id: int, b: GenerateIn):
    with db() as cur:
        if b.allergens is not None:
            allergens = [k for k in ALLERGEN_KEYS if k in set(b.allergens)]
            cur.execute(
                """INSERT INTO user_allergies (user_id, allergens, other_text, updated_at) VALUES (%s,%s,%s,now())
                   ON CONFLICT (user_id) DO UPDATE SET allergens=EXCLUDED.allergens, other_text=EXCLUDED.other_text, updated_at=now()""",
                (user_id, allergens, (b.allergies_other or "").strip()),
            )
        cur.execute("SELECT food_id FROM foods WHERE food_id = ANY(%s)", (list({*b.disliked_food_ids, *b.liked_food_ids}),))
        valid = {r["food_id"] for r in cur.fetchall()}
        dis = [i for i in dict.fromkeys(b.disliked_food_ids) if i in valid]
        lik = [i for i in dict.fromkeys(b.liked_food_ids) if i in valid and i not in dis]  # a food can't be both
        cur.execute(
            """INSERT INTO user_food_preferences (user_id, disliked_ids, disliked_other, liked_ids, liked_other, updated_at)
               VALUES (%s,%s,%s,%s,%s,now())
               ON CONFLICT (user_id) DO UPDATE SET disliked_ids=EXCLUDED.disliked_ids, disliked_other=EXCLUDED.disliked_other,
                 liked_ids=EXCLUDED.liked_ids, liked_other=EXCLUDED.liked_other, updated_at=now()""",
            (user_id, dis, b.disliked_other.strip(), lik, b.liked_other.strip()),
        )
        return {"disliked_ids": dis, "disliked_other": b.disliked_other.strip(),
                "liked_ids": lik, "liked_other": b.liked_other.strip()}


@app.post("/api/diet-plan/generate")
def generate_plan(b: Optional[GenerateIn] = None, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute("SELECT 1 FROM user_allergies WHERE user_id=%s", (user_id,))
        allergies_known = cur.fetchone() is not None
    if not allergies_known and (b is None or b.allergens is None):
        raise HTTPException(409, "Please answer the allergy question before generating a plan.")
    preferences = _save_plan_answers(user_id, b) if b is not None else None
    with db() as cur:
        cur.execute("SELECT age, height, gender, activity_level FROM profiles WHERE user_id=%s", (user_id,))
        p = cur.fetchone()
        cur.execute(LATEST_WEIGHT, (user_id,))
        w = cur.fetchone()
        cur.execute(LATEST_GOAL, (user_id,))
        g = cur.fetchone()
    if not p or not g or not w:
        raise HTTPException(409, "Finish your profile and goal first.")
    ctx = {"user_id": user_id,
           "profile": {"age": p["age"], "height": _f(p["height"]), "gender": p["gender"],
                       "activity_level": p["activity_level"], "weight": _f(w["weight"])},
           "goal": {"goal_type": g["goal_type"], "target_weight": _f(g["target_weight"]),
                    "daily_calories": g["daily_calories"]}}
    if preferences is None:  # old clients: use what was saved last time
        with db() as cur:
            cur.execute("""SELECT disliked_ids, disliked_other, liked_ids, liked_other
                           FROM user_food_preferences WHERE user_id=%s""", (user_id,))
            r = cur.fetchone()
        preferences = ({"disliked_ids": list(r["disliked_ids"]), "disliked_other": r["disliked_other"],
                        "liked_ids": list(r["liked_ids"]), "liked_other": r["liked_other"]} if r else None)
    ctx["preferences"] = preferences
    try:
        raw = generate_diet_plan(ctx)
    except NotImplementedError:
        raise HTTPException(501, "The diet model isn’t connected yet.")
    except Exception as e:
        logger.exception("Diet plan generation failed")
        _raise_if_busy(e)
        raise HTTPException(502, "The diet model couldn’t build a plan. Please try again.")
    unmatched, skipped = list(raw.get("unmatched") or []), list(raw.get("skipped") or [])
    try:
        plan = PlanIn.model_validate(raw)
    except ValidationError:
        raise HTTPException(502, "The diet model returned a plan in the wrong format.")
    ids = {i.food_id for d in plan.days for m in d.meals for i in m.items}
    with db() as cur:
        cur.execute("SELECT food_id FROM foods WHERE food_id = ANY(%s)", (list(ids),))
        if len(cur.fetchall()) != len(ids):
            raise HTTPException(502, "The diet model used a food that isn’t in the database.")
        cur.execute("UPDATE diet_plans SET is_active=FALSE WHERE user_id=%s", (user_id,))
        cur.execute(
            """INSERT INTO diet_plans (user_id, daily_calories, goal_type, notes, source)
               VALUES (%s,%s,%s,%s,%s) RETURNING plan_id""",
            (user_id, g["daily_calories"], g["goal_type"], plan.notes, plan.source),
        )
        plan_id = cur.fetchone()["plan_id"]
        for d in plan.days:
            for m in d.meals:
                cur.execute(
                    "INSERT INTO diet_plan_meals (plan_id, day_index, meal_type, title) VALUES (%s,%s,%s,%s) RETURNING plan_meal_id",
                    (plan_id, d.day_index, m.meal_type, m.title),
                )
                pm = cur.fetchone()["plan_meal_id"]
                for i in m.items:
                    cur.execute("INSERT INTO diet_plan_items (plan_meal_id, food_id, grams) VALUES (%s,%s,%s)", (pm, i.food_id, i.grams))
        return {"plan": _load_plan(cur, user_id), "unmatched": unmatched, "skipped": skipped}


@app.post("/api/diet-plan/meals/{plan_meal_id}/log")
def log_plan_meal(plan_meal_id: int, b: LogPlanMealIn, user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            """SELECT pm.meal_type FROM diet_plan_meals pm JOIN diet_plans p ON p.plan_id = pm.plan_id
               WHERE pm.plan_meal_id=%s AND p.user_id=%s""",
            (plan_meal_id, user_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Meal not found.")
        cur.execute("SELECT meal_id FROM meals WHERE user_id=%s AND meal_date=%s AND meal_type=%s LIMIT 1",
                    (user_id, b.day, row["meal_type"]))
        m = cur.fetchone()
        if m:
            meal_id = m["meal_id"]
        else:
            cur.execute("INSERT INTO meals (user_id, meal_date, meal_type) VALUES (%s,%s,%s) RETURNING meal_id",
                        (user_id, b.day, row["meal_type"]))
            meal_id = cur.fetchone()["meal_id"]
        cur.execute(
            """INSERT INTO meal_items (meal_id, food_id, portion, portion_unit)
               SELECT %s, food_id, grams, 'g' FROM diet_plan_items WHERE plan_meal_id=%s""",
            (meal_id, plan_meal_id),
        )
        return {"added": cur.rowcount}


@app.post("/api/chat")
def chat(b: ChatIn, user_id: int = Depends(current_user_id)):
    today = _entry_date(b.day)
    ctx = {
        "user_id": user_id,
        "today": today,
        "apply_actions": lambda actions: apply_chat_actions(user_id, actions, today),
    }
    try:
        return chat_reply(ctx, b.message.strip())
    except NotImplementedError:
        raise HTTPException(501, "The assistant isn’t connected yet.")
    except Exception as e:
        logger.exception("Assistant failed")
        _raise_if_busy(e)
        raise HTTPException(502, "The assistant is unavailable right now. Please try again.")


def apply_chat_actions(user_id: int, actions: list, today: date) -> list:
    """Runs the commands the chat understood (water / sleep / weight) through the same
    functions the dashboard buttons call, so validation and data rules stay in one place."""
    results = []
    for a in actions:
        kind = a["type"]
        day = today + timedelta(days=int(a.get("day_offset", 0)))
        res = {"type": kind, "day": str(day), "ok": True}
        try:
            if kind == "water":
                ml = float(a["amount_ml"])
                parts = max(1, -(-int(ml) // 2000))  # one entry holds at most 2000 ml
                for _ in range(parts):
                    add_water(WaterIn(amount_ml=round(ml / parts), day=day), user_id)
                res["value"] = ml
            elif kind == "water_undo":
                undo_water(day, user_id)
            elif kind == "sleep":
                save_sleep(SleepIn(hours=a["hours"], day=day), user_id)
                res["value"] = a["hours"]
            elif kind == "weight":
                log_weight(WeightIn(weight=a["kg"], day=day), user_id)
                res["value"] = a["kg"]
            else:
                continue
            d = dashboard(day, user_id)  # fresh totals for the confirmation message
            res["water_ml"], res["water_goal_ml"] = d["water_ml"], d["water_goal_ml"]
        except ValidationError:
            res.update(ok=False, error="that value looks out of range")
        except HTTPException as e:
            res.update(ok=False, error=str(e.detail))
        except Exception:
            logger.exception("Chat action %s failed", kind)
            res.update(ok=False, error="something went wrong")
        results.append(res)
    return results


# ---------- Food allergies (the diet planner and the chat assistant both read these) ----------
ALLERGEN_KEYS = ("peanuts", "tree_nuts", "milk", "eggs", "gluten", "fish", "shellfish", "soy", "sesame")


class AllergiesIn(BaseModel):
    allergens: list[Literal["peanuts", "tree_nuts", "milk", "eggs", "gluten", "fish", "shellfish", "soy", "sesame"]] = Field(
        default_factory=list, max_length=len(ALLERGEN_KEYS))
    other: str = Field(default="", max_length=300)


@app.get("/api/allergies")
def get_allergies(user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute("SELECT allergens, other_text FROM user_allergies WHERE user_id=%s", (user_id,))
        r = cur.fetchone()
    return {"allergens": list(r["allergens"]) if r else [], "other": r["other_text"] if r else "", "answered": r is not None}


@app.put("/api/allergies")
def save_allergies(b: AllergiesIn, user_id: int = Depends(current_user_id)):
    allergens = [k for k in ALLERGEN_KEYS if k in set(b.allergens)]  # de-duplicated, fixed order
    other = b.other.strip()
    with db() as cur:
        cur.execute(
            """INSERT INTO user_allergies (user_id, allergens, other_text, updated_at) VALUES (%s,%s,%s,now())
               ON CONFLICT (user_id) DO UPDATE SET allergens=EXCLUDED.allergens, other_text=EXCLUDED.other_text, updated_at=now()""",
            (user_id, allergens, other),
        )
    return {"allergens": allergens, "other": other}


# ---------- Body data (all optional): measurements + manual InBody values ----------
MEASURE_COLS = ["waist_cm", "hips_cm", "chest_cm", "arm_cm", "thigh_cm", "calf_cm"]
INBODY_COLS = ["body_fat_pct", "body_water_pct", "protein_pct", "bone_mass_kg"]


def _opt(lo, hi):
    return Field(default=None, ge=lo, le=hi)


class MeasurementIn(BaseModel):
    measured_on: Optional[date] = None
    waist_cm: Optional[float] = _opt(40, 250)
    hips_cm: Optional[float] = _opt(40, 250)
    chest_cm: Optional[float] = _opt(40, 250)
    arm_cm: Optional[float] = _opt(10, 80)
    thigh_cm: Optional[float] = _opt(20, 120)
    calf_cm: Optional[float] = _opt(15, 80)

    @model_validator(mode="after")
    def need_one(self):
        if all(getattr(self, c) is None for c in MEASURE_COLS):
            raise ValueError("Enter at least one value.")
        return self


class InbodyEntryIn(BaseModel):
    measured_on: Optional[date] = None
    body_fat_pct: Optional[float] = _opt(2, 70)
    body_water_pct: Optional[float] = _opt(30, 80)
    protein_pct: Optional[float] = _opt(5, 30)
    bone_mass_kg: Optional[float] = _opt(0.5, 10)

    @model_validator(mode="after")
    def need_one(self):
        if all(getattr(self, c) is None for c in INBODY_COLS):
            raise ValueError("Enter at least one value.")
        return self


def _entry_date(d: Optional[date]) -> date:
    d = d or date.today()
    if d > date.today() + timedelta(days=1):  # one day of slack for time zones
        raise HTTPException(422, "The date can’t be in the future.")
    return d


def _upsert(table: str, cols: list, user_id: int, b) -> int:
    day = _entry_date(b.measured_on)
    # a later entry on the same day only overwrites the fields that were filled in
    upd = ", ".join(f"{c} = COALESCE(EXCLUDED.{c}, {table}.{c})" for c in cols)
    with db() as cur:
        cur.execute(
            f"""INSERT INTO {table} (user_id, measured_on, {", ".join(cols)})
                VALUES (%s, %s, {", ".join(["%s"] * len(cols))})
                ON CONFLICT (user_id, measured_on) DO UPDATE SET {upd} RETURNING 1""",
            (user_id, day, *[getattr(b, c) for c in cols]),
        )
        return cur.rowcount


def _entries(table: str, id_col: str, cols: list, user_id: int, limit: int = 10):
    with db() as cur:
        cur.execute(
            f"""SELECT {id_col} AS id, measured_on, {", ".join(cols)} FROM {table}
                WHERE user_id=%s ORDER BY measured_on DESC, {id_col} DESC LIMIT %s""",
            (user_id, limit),
        )
        return [{"id": r["id"], "measured_on": str(r["measured_on"]),
                 **{c: (float(r[c]) if r[c] is not None else None) for c in cols}} for r in cur.fetchall()]


def _delete(table: str, id_col: str, entry_id: int, user_id: int):
    with db() as cur:
        cur.execute(f"DELETE FROM {table} WHERE {id_col}=%s AND user_id=%s", (entry_id, user_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Entry not found.")
    return {"ok": True}


@app.post("/api/body/measurements", status_code=201)
def add_measurements(b: MeasurementIn, user_id: int = Depends(current_user_id)):
    _upsert("body_measurements", MEASURE_COLS, user_id, b)
    return {"ok": True}


@app.get("/api/body/measurements")
def list_measurements(user_id: int = Depends(current_user_id)):
    return _entries("body_measurements", "measure_id", MEASURE_COLS, user_id)


@app.delete("/api/body/measurements/{entry_id}")
def delete_measurement(entry_id: int, user_id: int = Depends(current_user_id)):
    return _delete("body_measurements", "measure_id", entry_id, user_id)


@app.post("/api/body/inbody", status_code=201)
def add_inbody_entry(b: InbodyEntryIn, user_id: int = Depends(current_user_id)):
    _upsert("inbody_entries", INBODY_COLS, user_id, b)
    return {"ok": True}


@app.get("/api/body/inbody")
def list_inbody_entries(user_id: int = Depends(current_user_id)):
    return _entries("inbody_entries", "entry_id", INBODY_COLS, user_id)


@app.delete("/api/body/inbody/{entry_id}")
def delete_inbody_entry(entry_id: int, user_id: int = Depends(current_user_id)):
    return _delete("inbody_entries", "entry_id", entry_id, user_id)


# ---------- Weight logging + progress (data for the charts) ----------
class WeightIn(BaseModel):
    weight: float = Field(ge=30, le=300)
    day: date


@app.post("/api/weight", status_code=201)
def log_weight(b: WeightIn, user_id: int = Depends(current_user_id)):
    day = _entry_date(b.day)
    w = round(b.weight, 2)
    with db() as cur:
        # one weight per day: logging again on the same day corrects it
        cur.execute(
            """SELECT record_id FROM weight_history WHERE user_id=%s AND recorded_at::date=%s
               ORDER BY recorded_at DESC, record_id DESC LIMIT 1""",
            (user_id, day),
        )
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE weight_history SET weight=%s WHERE record_id=%s", (w, row["record_id"]))
        else:
            cur.execute(
                """INSERT INTO weight_history (user_id, weight, recorded_at)
                   VALUES (%s, %s, CASE WHEN %s = current_date THEN now() ELSE %s::date + time '12:00' END)""",
                (user_id, w, day, day),
            )
    return {"ok": True}


@app.get("/api/progress")
def progress(user_id: int = Depends(current_user_id)):
    with db() as cur:
        cur.execute(
            """SELECT day, weight FROM (
                 SELECT DISTINCT ON (recorded_at::date) recorded_at::date AS day, weight, recorded_at, record_id
                 FROM weight_history WHERE user_id=%s
                 ORDER BY recorded_at::date, recorded_at DESC, record_id DESC) t
               ORDER BY day DESC LIMIT 365""",
            (user_id,),
        )
        weights = cur.fetchall()
        cur.execute(LATEST_GOAL, (user_id,))
        g = cur.fetchone()
    return {
        "weights": [{"day": str(r["day"]), "weight": _f(r["weight"])} for r in reversed(weights)],
        "target_weight": _f(g["target_weight"]) if g else None,
        "measurements": list(reversed(_entries("body_measurements", "measure_id", MEASURE_COLS, user_id, 365))),
        "inbody": list(reversed(_entries("inbody_entries", "entry_id", INBODY_COLS, user_id, 365))),
    }


# After `npm run build`, FastAPI serves the React app too (one process, one port).
# During development, Vite serves the frontend instead and proxies /api here.
DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


class SPAStatic(StaticFiles):
    """Unknown paths (/profile, /diet ...) get index.html so React Router can handle them."""

    async def get_response(self, path, scope):
        if path == "api" or path.startswith("api/"):
            raise StarletteHTTPException(404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as ex:
            if ex.status_code == 404 and not path.startswith("assets/"):  # a missing asset must stay a 404, not HTML
                return await super().get_response("index.html", scope)
            raise


if DIST.is_dir():
    app.mount("/", SPAStatic(directory=DIST, html=True), name="web")