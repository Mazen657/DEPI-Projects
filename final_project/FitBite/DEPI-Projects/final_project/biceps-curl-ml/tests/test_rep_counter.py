import numpy as np

from src.pipeline import AnalysisPipeline
from src.temporal.rep_counter import RepDetector
from tests.conftest import make_session, run


def test_counts_clean_reps(cfg):
    sess = make_session(seed=3, n=6)
    pipe = AnalysisPipeline(cfg, run_inference=False)
    run(pipe, sess)
    assert pipe.rep_count == 6


def test_noise_does_not_double_count():
    det = RepDetector()
    rng = np.random.default_rng(0)
    events = 0
    for i in range(300):  # jittering around a constant angle, no real movement
        events += det.update(165 + rng.normal(0, 3), i / 15, i) is not None
    assert events == 0


def test_partial_curl_not_counted():
    det, ev = RepDetector(), 0
    angles = list(np.linspace(165, 140, 15)) + list(np.linspace(140, 165, 15)) + [165] * 20  # only a 25 deg dip
    for i, a in enumerate(angles):
        ev += det.update(a, i / 15, i) is not None
    assert ev == 0


def test_incomplete_rom_rep_still_counted_and_timeouts_reset(cfg):
    sess = make_session(seed=5, errors=[["incomplete_rom"]] * 4)
    pipe = AnalysisPipeline(cfg, run_inference=False)
    run(pipe, sess)
    assert pipe.rep_count == 4


def test_dropped_frames_are_tolerated(cfg):
    sess = make_session(seed=7, n=5)
    keep = np.random.default_rng(1).random(len(sess["t"])) > 0.15   # drop 15% more frames
    for k in ("t", "xy", "vis"):
        sess[k] = sess[k][keep]
    pipe = AnalysisPipeline(cfg, run_inference=False)
    run(pipe, sess)
    assert pipe.rep_count == 5
