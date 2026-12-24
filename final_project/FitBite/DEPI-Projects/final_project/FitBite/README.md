# FitBite

    FitBite/
      backend/    FastAPI + PostgreSQL   (.env lives here)
      frontend/   React + TypeScript (Vite)
      FitBite_RAG_system/   the AI brain (RAG + Groq). backend/ai.py loads it for /api/chat

## One-time setup
1. In pgAdmin (database "Fitbite" > Query Tool) run, in this order:
   - backend/schema.sql
   - backend/onboarding.sql
   - backend/home.sql
   - backend/profile.sql
   - backend/diet.sql
   - backend/body.sql
   - backend/allergies.sql
   - backend/seed_foods.sql   (optional starter foods; skip it if you load your own foods data)
   (all are safe to run more than once)
2. backend/.env must contain DATABASE_URL and JWT_SECRET (see .env.example)
3. From this folder:  npm run setup   (run it again whenever package.json changes, e.g. after adding react-router-dom)

## Connecting the RAG assistant (already wired in backend/ai.py)
- Put your key in FitBite_RAG_system/.env:  GROQ_API_KEY=...   (CHROMA_DB_PATH can stay; if that path
  isn't on this computer the app uses FitBite_RAG_system/chroma_db automatically)
- DATABASE_URL is taken from backend/.env, nothing to copy
- npm run setup   (installs the RAG packages too; the first run downloads the embedding model)

## Every day
    npm run dev        -> open http://localhost:5173   (backend + frontend together)

## Single-process mode (demo / deploy)
    npm run build
    npm start          -> http://localhost:8000

Uploaded InBody files are saved in backend/uploads (not committed to git).
