# Dataset & labeling

**Annotation file**: `data/annotations/annotations.jsonl`, one JSON object per repetition:
```json
{"video_id":"clip01","subject_id":"S007","exercise":"biceps_curl","rep_id":3,"start":12.4,"end":15.9,
 "label":"elbow_drift","errors":["elbow_drift","excessive_speed"],"camera_view":"side","landmarks":"clip01.npz"}
```
* `errors` is multi-label (empty list = correct). Allowed: `elbow_drift, body_swing, incomplete_rom, excessive_speed`.
* `start`/`end` are seconds in the video. If omitted for a video, its single `label/errors` is applied to every detected rep.
* `subject_id` drives the 70/15/15 **subject-wise** split (no subject in two partitions).

**Real data workflow**
1. Put videos in `data/raw/` (e.g. the Kaggle gym video set filtered to biceps curls + your own recordings of correct and deliberately incorrect reps, several people, distances, lights, backgrounds).
2. `python scripts/download_pose_model.py` (if your MediaPipe needs it), then `python -m src.pose.extract_landmarks`.
3. Write the annotations file. 4. `python -m src.training.train --tune`. 5. `python -m src.evaluation.evaluate`.

**Synthetic data** (`python -m src.training.synthetic`) mimics the same npz/annotation format so the full pipeline can be run
without real data. Models trained on it validate the *plumbing*, not real-world accuracy. The excessive-speed and
other thresholds must be re-derived from real labeled data (PRD section 10.4).
