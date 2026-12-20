"""Example: reuse the exact trained checkpoint from another Python backend."""
from pathlib import Path
from inference import get_model_bundle, predict_image

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# This loads PROJECT_ROOT/models/nutrifit_motmaen_classifier.keras.
bundle = get_model_bundle()

# Replace with a real image path received by your backend.
image_path = PROJECT_ROOT / "sample_meal.jpg"
report = predict_image(image_path, bundle=bundle, top_k=3)

print("Arabic dish:", report["food"]["name_ar"])
print("English dish:", report["food"]["name_en"])
print("Confidence:", report["recognition"]["confidence_percent"])
print("Country association:", report["food"]["country_association"])
print("Typical ingredients:", report["ingredients"]["items"])
print("JSON report:", report)
