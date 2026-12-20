"""FastAPI adapter for the same NutriFit Keras checkpoint used by app.py."""
from __future__ import annotations

import io
import os
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from inference import get_model_bundle, predict_image, validate_deployment_files

app = FastAPI(
    title="NutriFit AI Food Recognition API",
    version="1.0.0",
    description="Egyptian dish classification using the Motmaen-trained MobileNetV2 checkpoint.",
)

origins = [x.strip() for x in os.getenv("NUTRIFIT_CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = 12 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


@app.get("/health")
def health() -> dict[str, Any]:
    info = validate_deployment_files()
    return {
        "status": "ok",
        "checkpoint_present": True,
        "model_file": "models/nutrifit_motmaen_classifier.keras",
        "num_classes": len(info["class_names"]),
    }


@app.get("/model-info")
def model_info() -> dict[str, Any]:
    info = validate_deployment_files()
    metrics = info.get("metrics", {})
    return {
        "model_name": info["manifest"].get("model_name"),
        "model_version": info["manifest"].get("model_version"),
        "architecture": info["manifest"].get("architecture"),
        "classes": [
            {
                "model_label": label,
                "name_en": info["class_metadata"][label]["name_en"],
                "name_ar": info["class_metadata"][label]["name_ar"],
            }
            for label in info["class_names"]
        ],
        "recorded_test_metrics": metrics,
    }


@app.post("/predict")
async def predict(
    file: UploadFile = File(..., description="JPG, PNG or WEBP food photo"),
    top_k: int = Query(3, ge=1, le=9),
    review_threshold: float = Query(0.55, ge=0.0, le=1.0),
) -> dict[str, Any]:
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPG, PNG or WEBP image.")
    payload = await file.read(MAX_UPLOAD_BYTES + 1)
    if not payload:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds the 12 MB upload limit.")
    try:
        bundle = get_model_bundle()
        report = predict_image(
            io.BytesIO(payload),
            bundle=bundle,
            top_k=top_k,
            review_threshold=review_threshold,
        )
        report["image"]["filename"] = file.filename
        return report
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Prediction failed: {exc}") from exc
