"""Reusable NutriFit Motmaen inference module.

The model checkpoint expected by this module is:
    models/nutrifit_motmaen_classifier.keras

Important: MobileNetV2 preprocessing is already embedded in the exported Keras
model. Pass RGB pixel values in the 0..255 range; do not preprocess them again.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, BinaryIO

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

PROJECT_ROOT = Path(__file__).resolve().parent
MODEL_DIR = PROJECT_ROOT / "models"
MODEL_FILE = MODEL_DIR / "nutrifit_motmaen_classifier.keras"
CLASS_NAMES_FILE = PROJECT_ROOT / "class_names.json"
CLASS_METADATA_FILE = PROJECT_ROOT / "class_metadata.json"
MANIFEST_FILE = PROJECT_ROOT / "model_manifest.json"
METRICS_FILE = PROJECT_ROOT / "evaluation_metrics.json"

# The training run exported nine output units. Keep this exact order aligned
# with the model's softmax outputs; never alphabetically sort this list.
EXPECTED_CLASS_COUNT = 9


def _read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"Required deployment file was not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_deployment_files() -> dict[str, Any]:
    """Validate all non-model deployment artifacts without importing TensorFlow."""
    names = _read_json(CLASS_NAMES_FILE)
    metadata = _read_json(CLASS_METADATA_FILE)
    manifest = _read_json(MANIFEST_FILE)
    metrics = _read_json(METRICS_FILE) if METRICS_FILE.exists() else {}

    if not isinstance(names, list) or len(names) != EXPECTED_CLASS_COUNT:
        raise ValueError(
            f"Expected exactly {EXPECTED_CLASS_COUNT} class labels in {CLASS_NAMES_FILE.name}; "
            f"got {len(names) if isinstance(names, list) else type(names).__name__}."
        )
    missing = [label for label in names if label not in metadata]
    if missing:
        raise ValueError(f"Metadata mapping is missing model output labels: {missing}")
    model_file = MODEL_DIR / manifest.get("model_file", "")
    if not model_file.is_file():
        raise FileNotFoundError(
            f"Model checkpoint is missing: {model_file}. Keep the models/ folder intact."
        )
    if manifest.get("input", {}).get("shape") != [224, 224, 3]:
        raise ValueError("Unexpected input shape in model_manifest.json; expected [224, 224, 3].")
    return {
        "class_names": names,
        "class_metadata": metadata,
        "manifest": manifest,
        "metrics": metrics,
        "model_path": model_file,
    }


def load_model_bundle() -> dict[str, Any]:
    """Load and cache the Keras model and its aligned metadata."""
    info = validate_deployment_files()
    try:
        import tensorflow as tf
    except ImportError as exc:  # pragma: no cover - depends on deployment env
        raise RuntimeError(
            "TensorFlow is not installed. Run: pip install -r requirements.txt"
        ) from exc

    model = tf.keras.models.load_model(info["model_path"], compile=False)
    output_count = int(model.output_shape[-1])
    if output_count != len(info["class_names"]):
        raise ValueError(
            f"Checkpoint outputs {output_count} classes but class_names.json has "
            f"{len(info['class_names'])}. Do not change class_names.json independently."
        )
    return {**info, "model": model}


@lru_cache(maxsize=1)
def get_model_bundle() -> dict[str, Any]:
    """Cached loader suitable for Streamlit and FastAPI."""
    return load_model_bundle()


def _open_rgb_image(image: Any) -> tuple[Image.Image, str | None]:
    filename = getattr(image, "name", None)
    try:
        if isinstance(image, Image.Image):
            im = image
            filename = filename or getattr(image, "filename", None)
        elif isinstance(image, (str, Path)):
            p = Path(image)
            filename = filename or p.name
            im = Image.open(p)
        else:
            if hasattr(image, "seek"):
                image.seek(0)
            im = Image.open(image)
        im = ImageOps.exif_transpose(im).convert("RGB")
        # Guard against malformed/extremely large uploads.
        if im.width < 32 or im.height < 32:
            raise ValueError("Image is too small. Please upload an image at least 32×32 pixels.")
        if im.width * im.height > 35_000_000:
            raise ValueError("Image is too large (over 35 megapixels). Resize it and try again.")
        return im, filename
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("The uploaded file is not a readable image. Use JPG, PNG, or WEBP.") from exc


def predict_image(
    image: Any,
    bundle: dict[str, Any] | None = None,
    top_k: int = 3,
    review_threshold: float = 0.55,
) -> dict[str, Any]:
    """Classify one image and return a JSON-serializable NutriFit report."""
    bundle = bundle or get_model_bundle()
    im, filename = _open_rgb_image(image)
    input_shape = bundle["manifest"].get("input", {}).get("shape", [224, 224, 3])
    target_h, target_w = int(input_shape[0]), int(input_shape[1])
    resized = im.resize((target_w, target_h), Image.Resampling.BILINEAR)

    # IMPORTANT: preprocessing is inside the Keras graph (MobileNetV2
    # preprocess_input). The serving input must remain RGB floats 0..255.
    x = np.asarray(resized, dtype=np.float32)[None, ...]
    probs = np.asarray(bundle["model"].predict(x, verbose=0))[0].astype(float)
    if probs.ndim != 1 or probs.size != len(bundle["class_names"]):
        raise ValueError("Model output shape does not match the exported class mapping.")
    if not np.all(np.isfinite(probs)):
        raise ValueError("Model produced invalid probabilities.")

    # Keras softmax should sum to 1. Normalize defensively for reporting only.
    total = float(probs.sum())
    if total <= 0:
        raise ValueError("Model returned an invalid probability vector.")
    probs = probs / total
    k = max(1, min(int(top_k), len(probs)))
    order = np.argsort(probs)[::-1][:k]
    labels = bundle["class_names"]
    class_metadata = bundle["class_metadata"]

    top_predictions = []
    for idx in order:
        label = labels[int(idx)]
        meta = class_metadata[label]
        confidence = float(probs[int(idx)])
        top_predictions.append({
            "model_label": label,
            "name_en": meta["name_en"],
            "name_ar": meta["name_ar"],
            "confidence": round(confidence, 6),
            "confidence_percent": round(confidence * 100, 2),
        })

    best_idx = int(order[0])
    predicted_label = labels[best_idx]
    dish = class_metadata[predicted_label]
    confidence = float(probs[best_idx])
    is_low_confidence = confidence < float(review_threshold)

    report = {
        "schema_version": "1.1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": {
            "name": bundle["manifest"].get("model_name", "NutriFit AI Motmaen Food Classifier"),
            "version": bundle["manifest"].get("model_version", "1.0.0"),
            "architecture": bundle["manifest"].get("architecture", "MobileNetV2"),
            "checkpoint_file": "models/nutrifit_motmaen_classifier.keras",
        },
        "image": {
            "filename": filename,
            "width": int(im.width),
            "height": int(im.height),
        },
        "recognition": {
            "predicted_label": predicted_label,
            "confidence": round(confidence, 6),
            "confidence_percent": round(confidence * 100, 2),
            "review_status": "needs_review_low_confidence" if is_low_confidence else "model_prediction",
            "review_threshold": float(review_threshold),
            "top_predictions": top_predictions,
        },
        "food": {
            "name_en": dish["name_en"],
            "name_ar": dish["name_ar"],
            "country_association": dish.get("country_association"),
            "cuisine": dish.get("cuisine"),
            "origin_note": dish.get("origin_note"),
        },
        "ingredients": {
            "items": dish.get("ingredients", []),
            "optional_items": dish.get("optional_ingredients", []),
            "potential_allergens": dish.get("potential_allergens", []),
            "source_type": dish.get("metadata_source_type", "curated_typical_recipe_reference"),
            "visual_verification": "not_performed_classifier_only",
            "note": "Typical dish ingredients from curated metadata; they were not individually detected in this image.",
        },
        "nutrition": {
            "status": "not_available_recipe_and_portion_required",
            "basis": None,
            "serving_size_g": None,
            "calories_kcal": None,
            "protein_g": None,
            "carbohydrates_g": None,
            "fat_g": None,
            "fiber_g": None,
            "note": "Nutrition is not estimated from this image. Connect a verified recipe and serving size to calculate it.",
        },
        "limitations": [
            "The classifier predicts only among the nine trained classes; an unrelated image may still receive a class prediction.",
            "Country is the dish/cuisine association, not the agricultural origin of its ingredients.",
            "Ingredients are typical recipe metadata, not individual visual detections.",
            "Serving weight and nutrition values are not calculated by this classifier.",
        ],
    }
    return report
