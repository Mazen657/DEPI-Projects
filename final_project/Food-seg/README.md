# NutriFit AI — Motmaen Web Test

Professional Streamlit image-upload demo plus a reusable inference module and a FastAPI adapter.

**Model artifact:** `models/nutrifit_motmaen_classifier.keras`

Start the web test:

```bash
pip install -r requirements.txt
streamlit run app.py
```

Start the API:

```bash
uvicorn api:app --host 0.0.0.0 --port 8000
```

See [README_AR.md](README_AR.md) for setup, deployment, and model integration details.
