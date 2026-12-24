# Biceps Curl Form Analysis - ML component

Python service implementing the PRD: pose -> features -> repetition detection -> ML error detection -> 0-100 quality score ->
rate-limited feedback, exposed to Flutter over REST + WebSocket.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                                   # 28 tests
python -m src.api.run --port 8000                  # service (uses models/classifier/model.joblib)
```
Newer MediaPipe releases need the pose model file: `python scripts/download_pose_model.py`.

## Important honesty notes
* **The shipped model is trained on synthetic data** (`python -m src.training.synthetic`), because no labeled form-error data was available. Its near-perfect scores (macro-F1 ~0.98 on held-out *synthetic* subjects) only show the pipeline works; they say nothing about real-world accuracy. Record/label real data (docs/DATASET.md) and retrain: `python -m src.training.train --tune`.
* **MediaPipe was not exercised on real camera video in the build environment** (the pose model download was unreachable). The estimator code supports both the legacy `solutions` API and the Tasks `PoseLandmarker`; run `python -m src.evaluation.benchmark --video your_clip.mp4` on your hardware to verify pose quality and the <100 ms / 10-15 FPS targets (measured here: 0.35 ms mean for everything *after* pose).
* Landmark-to-feature thresholds (rep detection angles, score weights/bands, rule fallback) are initial values in `configs/default.yaml`, to be validated experimentally as the PRD requires.

## Layout (PRD section 28)
`src/pose` landmarks + MediaPipe + video extraction | `src/features` angles/spatial/temporal/stability features |
`src/temporal` rep state machine + buffer | `src/training` synthetic data, dataset, subject split, RF/XGBoost training |
`src/inference` model loading + rule-based fallback | `src/scoring` | `src/feedback` | `src/api` FastAPI + sessions |
`src/pipeline.py` per-session orchestration | `src/evaluation` metrics, end-to-end eval, latency benchmark |
`configs/default.yaml` all thresholds | `tests/` | `docs/` protocol, Flutter guide, dataset | `reports/` evaluation output.

## Workflows
```bash
python -m src.training.synthetic --out data --subjects 60       # or your real data (docs/DATASET.md)
python -m src.training.train --data-dir data [--tune]           # RF baseline + XGBoost, subject-wise split/CV, thresholds on val
python -m src.evaluation.evaluate --data-dir data --split test  # rep counting, per-class P/R/F1, false-feedback, score stability
python -m src.evaluation.benchmark [--video clip.mp4]           # latency / FPS
```
Training records dataset hash, feature version, params, thresholds, library versions and metrics in
`models/classifier/model_metadata.json`. The model is a replaceable file (`model.path` in config); the Flutter UI never changes.

## Design decisions
* Repetitions are segmented first (hysteresis state machine, double-count safe); each rep is classified from its window features. Training uses the *same* pipeline code as serving, so there is no train/serve skew.
* Features are scale-normalised by torso length and image-aspect corrected; the better visible arm is auto-locked (left/right).
* Model selection prefers the simpler Random Forest unless XGBoost is clearly better (PRD section 15); the LSTM option is intentionally not built (only justified if classical models fail on real data).
* Privacy: frames are decoded in memory and never stored. Security: clients can't submit model results; landmark input is off by default.
* Feedback is generated per completed rep (about every 2-4 s), then cooled down (8 s per message) and held (4 s).
* Limits: single person, standing dumbbell curl, side / ~45 degree view, one arm analysed at a time (architecture supports both).

## PRD acceptance mapping
1 live input: WS image frames | 2 pose: MediaPipe + low-confidence gate | 3-5 reps/errors: `rep_counter`, classifier | 6 score: `scoring` | 7 feedback: `feedback` | 8 interface: `docs/PROTOCOL.md` | 9 unseen-subject eval: `evaluate.py` | 10 latency: `benchmark.py` | 11 versioned replaceable model | 12 tests: `tests/`.
Flutter UI (Phase 10) is out of this component; see `docs/FLUTTER_INTEGRATION.md`.
