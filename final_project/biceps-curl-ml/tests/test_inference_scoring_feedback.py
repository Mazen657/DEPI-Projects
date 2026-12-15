import numpy as np
import pytest

from src.feedback.generator import FeedbackEngine
from src.features.extractor import FEATURE_NAMES
from src.inference.model import RuleBasedClassifier, load_classifier
from src.pipeline import AnalysisPipeline
from src.scoring.scorer import RepScorer
from tests.conftest import make_session, run


def _feat(cfg, errors, seed=11):
    pipe = AnalysisPipeline(cfg, run_inference=False)
    run(pipe, make_session(seed=seed, errors=[errors] * 3))
    return pipe.reps[1].features


def test_trained_model_loads_and_detects_each_error(cfg):
    clf = load_classifier(cfg)
    assert clf.kind == "trained" and set(clf.classes) == set(cfg["classes"])
    for err in cfg["classes"]:
        probs = clf.predict_proba(_feat(cfg, [err]))
        assert err in clf.detect(probs), (err, probs)
    assert clf.detect(clf.predict_proba(_feat(cfg, []))) == []


def test_rule_based_fallback(cfg):
    clf = RuleBasedClassifier(cfg)
    for err in cfg["classes"]:
        assert err in clf.detect(clf.predict_proba(_feat(cfg, [err])))
    assert clf.detect(clf.predict_proba(_feat(cfg, []))) == []


def test_missing_model_falls_back(cfg):
    assert load_classifier(cfg, "models/classifier/does_not_exist.joblib").kind == "rule_based"


def test_scores_in_range_and_ordered(cfg):
    sc = RepScorer(cfg["scoring"])
    good, bad = sc.score(_feat(cfg, [])), sc.score(_feat(cfg, ["elbow_drift", "body_swing", "incomplete_rom", "excessive_speed"]))
    assert 0 <= bad.total < good.total <= 100 and good.total > 85
    assert set(good.components) == set(cfg["scoring"]["weights"])
    assert sum(cfg["scoring"]["weights"].values()) == pytest.approx(1.0)


def test_ml_probability_lowers_score(cfg):
    sc, f = RepScorer(cfg["scoring"]), _feat(cfg, [])
    assert sc.score(f, {"elbow_drift": 1.0}).total < sc.score(f, {}).total


def test_feedback_rate_limited(cfg):
    fb = FeedbackEngine(cfg["feedback"])
    assert fb.on_rep(["elbow_drift"], 0.0) == cfg["feedback"]["messages"]["elbow_drift"]
    assert fb.on_rep(["elbow_drift"], 3.0) is None                       # cooldown: not repeated
    assert fb.current(3.0) != "" and fb.current(10.0) == ""             # held, then expires
    assert fb.on_rep(["elbow_drift"], 9.0) is not None                  # allowed again after cooldown
    assert fb.on_rep([], 30.0) == cfg["feedback"]["positive_message"]
    assert fb.on_rep(["body_swing", "excessive_speed"], 60.0) == cfg["feedback"]["messages"]["body_swing"]  # priority order
