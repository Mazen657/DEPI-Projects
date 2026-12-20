import json
from pathlib import Path

import numpy as np
from PIL import Image

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inference import validate_deployment_files, predict_image


def test_deployment_artifacts_and_label_mapping():
    info = validate_deployment_files()
    assert len(info["class_names"]) == 9
    assert all(label in info["class_metadata"] for label in info["class_names"])
    assert info["model_path"].name == "nutrifit_motmaen_classifier.keras"


def test_prediction_json_contract_with_fake_model():
    info = validate_deployment_files()

    class FakeModel:
        output_shape = (None, 9)
        def predict(self, x, verbose=0):
            probs = np.zeros((1, 9), dtype=np.float32)
            probs[0, 3] = 0.91
            probs[0, 1] = 0.06
            probs[0, 0] = 0.03
            return probs

    bundle = {
        **info,
        "model": FakeModel(),
    }
    image = Image.new("RGB", (320, 240), color=(180, 90, 40))
    report = predict_image(image, bundle=bundle)
    assert report["food"]["name_ar"] == "كشري"
    assert report["recognition"]["predicted_label"] == "Koshari"
    assert report["nutrition"]["calories_kcal"] is None
    assert report["ingredients"]["visual_verification"] == "not_performed_classifier_only"
    json.dumps(report, ensure_ascii=False)
