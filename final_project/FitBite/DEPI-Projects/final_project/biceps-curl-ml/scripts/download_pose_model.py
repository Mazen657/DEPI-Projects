"""Download the MediaPipe PoseLandmarker model (needed only with MediaPipe versions that dropped the legacy
`mp.solutions.pose` API). Run once:  python scripts/download_pose_model.py"""
import urllib.request
from pathlib import Path

URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
dest = Path(__file__).resolve().parents[1] / "models" / "pose" / "pose_landmarker_lite.task"
dest.parent.mkdir(parents=True, exist_ok=True)
urllib.request.urlretrieve(URL, dest)
print("saved", dest)
