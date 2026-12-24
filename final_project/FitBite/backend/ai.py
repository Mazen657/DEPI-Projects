"""Where the ML models plug in. The chat assistant is connected to the RAG system in
FitBite_RAG_system/. The diet-plan generator uses the same RAG project (app/planner.py)."""
import logging
import sys
import threading
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

logger = logging.getLogger("fitbite.ai")


def generate_diet_plan(ctx: dict[str, Any]) -> dict[str, Any]:
    """ctx = {"user_id": int,
              "profile": {"age", "height", "gender", "activity_level", "weight"},
              "goal": {"goal_type", "target_weight", "daily_calories"}}

    Return:
      {"source": "my-model-v1", "notes": "optional text shown above the plan",
       "unmatched": [...], "skipped": [...],   # optional: wanted foods not found / blocked (shown to the user)
       "days": [{"day_index": 1,                      # 1..7
                 "meals": [{"meal_type": "breakfast",  # breakfast | lunch | dinner | snack
                            "title": "optional",
                            "items": [{"food_id": 12, "grams": 150}]}]}]}

    food_id must exist in the foods table. Calories and macros are computed from foods in code,
    so the model only chooses foods and amounts (no arithmetic by the LLM)."""
    agent = _get_agent()
    from app.database import fetch_allergies, fetch_foods
    from app.planner import build_plan

    # ctx["preferences"] = {"disliked_ids", "disliked_other", "liked_ids", "liked_other"} (saved by main.py
    # from the questions the user answered just before generating the plan).
    return build_plan(agent.llm, ctx["profile"], ctx["goal"], fetch_foods(), fetch_allergies(ctx["user_id"]),
                      ctx.get("preferences"))


def chat_reply(ctx: dict[str, Any], message: str) -> dict[str, Any]:
    """Chat answer from the FitBite RAG system (FitBite_RAG_system/), personalised with
    the logged-in user's data. Returns {"reply": "text", "references": [{"title", "url"}]}."""
    return _get_agent().answer(message, user_id=ctx.get("user_id"))


# ---------------------------------------------------------------------------
# RAG connection. The RAG project lives next to backend/ (FitBite/FitBite_RAG_system)
# and is loaded lazily, once, so the API starts fast and the heavy models
# (embeddings, BM25 index) are not loaded per request.
# ---------------------------------------------------------------------------
RAG_DIR = Path(__file__).resolve().parent.parent / "FitBite_RAG_system"

_agent = None
_agent_lock = threading.Lock()


def _get_agent():
    global _agent
    if _agent is not None:
        return _agent
    with _agent_lock:
        if _agent is None:
            # Make DATABASE_URL (backend/.env) visible to the RAG before it reads its own .env
            load_dotenv(Path(__file__).resolve().parent / ".env")
            if not RAG_DIR.is_dir():
                raise RuntimeError(f"RAG folder not found: {RAG_DIR}")
            if str(RAG_DIR) not in sys.path:
                sys.path.insert(0, str(RAG_DIR))
            from app.agent import NutritionAgent  # the RAG's own `app` package

            _agent = NutritionAgent()
    return _agent


def synonym_food_search(q: str, foods: list[dict], limit: int = 20) -> list[dict]:
    """Foods whose name matches the typed word OR one of its synonyms (app/synonyms.py),
    e.g. typing "دجاج" or "chicken" finds "صدور فراخ مشوية". Pure Python: no models are loaded."""
    try:
        if str(RAG_DIR) not in sys.path:
            sys.path.insert(0, str(RAG_DIR))
        from app.allergies import is_blocked
        from app.synonyms import expand_terms, fuzzy_terms

        terms = expand_terms([q])
        hits = [f for f in foods if is_blocked(f, terms)]
        if not hits:  # typo rescue
            close = fuzzy_terms(q, [f"{f['food_name']} {f.get('name_ar') or ''}" for f in foods])
            hits = [f for f in foods if close and is_blocked(f, expand_terms(close))]
        return hits[:limit]
    except Exception:
        logger.exception("Synonym search failed")
        return []


def warmup() -> None:
    """Load the RAG in the background at startup so the first chat message isn't slow.
    A failure here is only logged; chat_reply will retry and report the error."""
    try:
        _get_agent()
        logger.info("RAG assistant loaded")
    except Exception:
        logger.exception("RAG assistant failed to load")
