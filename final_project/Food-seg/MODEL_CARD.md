# NutriFit AI — Motmaen Food Classifier

## Model artifact

- **Exact file used by the web app and API:** `models/nutrifit_motmaen_classifier.keras`
- Architecture: MobileNetV2 transfer learning
- Framework: TensorFlow / Keras
- Input: RGB, 224 × 224, float32 values in `[0, 255]`
- Output: 9-way softmax, ordered by `class_names.json`
- MobileNetV2 preprocessing is embedded in the exported Keras graph. Do not preprocess the image a second time.

## Classes

The model checkpoint has **9 outputs**, not 10:

1. Fattah
2. Fool
3. Hawawshy
4. Koshari
5. Kunafa
6. Mahshy El Kosa
7. Ptata
8. Taameya
9. Umm Ali

`class_metadata.json` maps the exact model output labels to readable Arabic/English dish details. The `Ptata` label is retained exactly as trained; its display metadata follows the existing project mapping to baked sweet potato and should be checked against the original class images before a public launch.

## Recorded evaluation report

The supplied evaluation file records 765 train images, 160 validation images, 135 test images, 88.89% test accuracy and 0.889 test macro-F1. These are copied from the training artifact provided to this deployment package; this package does not independently rerun the evaluation.

## Interpretation limits

- The model chooses among these nine classes. It does not have an explicit unknown-food class, so unrelated images may still be assigned one of the nine labels.
- Confidence is the model's softmax output and has not been probability-calibrated.
- Ingredients are typical curated recipe metadata, not pixel-level ingredient detections from the uploaded image.
- Country means dish/cuisine association; it does not identify where the crops or ingredients were produced.
- Calories and macros remain null until a verified recipe, ingredient quantities and serving size are connected.
