import base64

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import load_config
from src.pose.estimator import ReplayPoseEstimator
from tests.conftest import make_session, poses


def _client(**over):
    cfg = load_config(overrides={"api": {"allow_client_landmarks": True, **over}})
    return TestClient(create_app(cfg)), cfg


def test_health_model_and_rest_session_lifecycle():
    c, _ = _client()
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/api/v1/model").json()["model_version"]
    sid = c.post("/api/v1/sessions", json={"exercise": "biceps_curl"}).json()["session_id"]
    assert c.get(f"/api/v1/sessions/{sid}").status_code == 200
    assert c.get(f"/api/v1/sessions/{sid}/summary").json()["total_reps"] == 0
    assert c.delete(f"/api/v1/sessions/{sid}").status_code == 204
    assert c.get(f"/api/v1/sessions/{sid}").status_code == 404
    assert c.post("/api/v1/sessions", json={"exercise": "squat"}).status_code == 400


def test_websocket_full_session_with_landmarks():
    c, _ = _client()
    sess = make_session(seed=31, errors=[[], ["elbow_drift"], []])
    with c.websocket_connect("/api/v1/analyze/abc123") as ws:
        ws.send_json({"type": "start", "protocol_version": "1.0", "exercise": "biceps_curl"})
        assert ws.receive_json()["type"] == "session_started"
        last = None
        for i, (p, t) in enumerate(poses(sess)):
            lm = np.column_stack([p.xy, p.visibility]).tolist()
            ws.send_json({"type": "frame", "frame_id": i, "timestamp": 1712345678000 + t * 1000, "landmarks": lm, "aspect": p.aspect})
            last = ws.receive_json()
            assert last["type"] == "result" and last["frame_id"] == i
        assert last["rep_count"] == 3 and last["session_id"] == "abc123"
        ws.send_json({"type": "end"})
        summary = ws.receive_json()
        assert summary["type"] == "summary" and summary["total_reps"] == 3 and summary["most_common_error"] == "elbow_drift"


def test_websocket_image_path_uses_server_side_pose():
    import cv2
    cfg = load_config()
    sess = make_session(seed=32, n=2)
    est = ReplayPoseEstimator(p for p, _ in poses(sess))
    c = TestClient(create_app(cfg, estimator_factory=lambda: est))
    ok, buf = cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))
    b64 = base64.b64encode(buf.tobytes()).decode()
    with c.websocket_connect("/api/v1/analyze/img1") as ws:
        for i, (_, t) in enumerate(poses(sess)):
            ws.send_json({"type": "frame", "frame_id": i, "timestamp": t * 1000, "image": b64})
            r = ws.receive_json()
        assert r["rep_count"] == 2


def test_client_landmarks_rejected_by_default_and_bad_messages():
    c = TestClient(create_app(load_config()))
    with c.websocket_connect("/api/v1/analyze/s1") as ws:
        ws.send_json({"type": "frame", "frame_id": 1, "timestamp": 1, "landmarks": [[0, 0, 1]] * 33})
        assert ws.receive_json()["code"] == "landmarks_disabled"
        ws.send_json({"type": "frame", "timestamp": 1})
        assert ws.receive_json()["code"] == "bad_message"
        ws.send_json({"type": "start", "protocol_version": "9.0"})
        assert ws.receive_json()["code"] == "unsupported_protocol"
        ws.send_json({"type": "frame", "frame_id": 2, "timestamp": 2, "image": "not-an-image"})
        assert ws.receive_json()["code"] == "bad_image"
