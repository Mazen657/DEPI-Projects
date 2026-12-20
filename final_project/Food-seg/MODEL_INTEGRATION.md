# Which file does the website/backend use?

The **only trained model checkpoint** in this project is:

`models/nutrifit_motmaen_classifier.keras`

Do not rename it unless you also update `model_manifest.json` and `inference.py`. It is the MobileNetV2 Keras checkpoint with nine softmax output units.

The checkpoint alone is not enough to display Arabic names and dish details. Keep these support files beside it:

- `class_names.json`: exact output order;
- `class_metadata.json`: maps model labels to Arabic/English names, cuisine and typical ingredients;
- `model_manifest.json`: input shape and serving/runtime metadata;
- `inference.py`: loads that exact checkpoint and turns probabilities into a JSON report.

## Use it from your own Python backend

```python
from inference import get_model_bundle, predict_image

bundle = get_model_bundle()
result = predict_image("/path/to/meal.jpg", bundle=bundle, top_k=3)
```

## Use it from another frontend

Run `uvicorn api:app --host 0.0.0.0 --port 8000`, then POST the image as multipart field `file` to `/predict`. The frontend does not load `.keras` directly; the backend loads it and returns JSON.
