import numpy as np

from src.feedback.generator import POSE_UNCLEAR_MESSAGE
from src.pipeline import AnalysisPipeline
from src.pose.landmarks import PoseFrame
from tests.conftest import make_session, poses, run


def test_end_to_end_session(cfg):
    errors = [[], ["elbow_drift"], [], ["excessive_speed"], ["body_swing"], []]
    sess = make_session(seed=21, errors=errors)
    pipe = AnalysisPipeline(cfg)
    results = run(pipe, sess)
    assert pipe.rep_count == 6
    got = [{e["type"] for e in r.errors} for r in pipe.reps]
    assert got == [set(e) for e in errors]
    summ = pipe.summary()
    assert summ["total_reps"] == 6 and summ["good_reps"] + summ["incorrect_reps"] == 6 and summ["most_common_error"] is not None
    assert any(r["feedback"] for r in results) and all(r["type"] == "result" for r in results)


def test_auto_selects_visible_arm(cfg):
    for seed in range(1, 8):
        sess = make_session(seed=seed, n=3)
        pipe = AnalysisPipeline(cfg, run_inference=False)
        run(pipe, sess)
        assert pipe.side == sess["side"]


def test_low_confidence_never_produces_evaluation(cfg):
    sess = make_session(seed=2, n=3)
    pipe = AnalysisPipeline(cfg)
    last = None
    for p, t in poses(sess):
        p.visibility[:] = 0.1               # whole body barely visible
        last = pipe.process_pose(p, t)
    assert pipe.rep_count == 0 and last["pose_ok"] is False
    assert last["feedback"] == POSE_UNCLEAR_MESSAGE and last["score"] is None


def test_no_pose_and_out_of_order_frames(cfg):
    pipe = AnalysisPipeline(cfg)
    assert pipe.process_pose(None, 0.0)["pose_ok"] is False
    sess = make_session(seed=4, n=2)
    p, t = poses(sess)[0]
    pipe.process_pose(p, 5.0)
    assert pipe.process_pose(p, 4.0)["note"] == "stale_frame"


def test_sessions_are_isolated(cfg):
    a, b = AnalysisPipeline(cfg), AnalysisPipeline(cfg)
    run(a, make_session(seed=3, n=4))
    assert a.rep_count == 4 and b.rep_count == 0


def test_latency_target_on_feature_inference_path(cfg):
    pipe = AnalysisPipeline(cfg)
    run(pipe, make_session(seed=9, n=6))
    assert pipe.latency.stats()["p95_ms"] < cfg["performance"]["max_latency_ms"]
