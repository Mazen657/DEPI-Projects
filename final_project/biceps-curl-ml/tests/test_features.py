import numpy as np
import pytest

from src.features.extractor import FEATURE_NAMES, angle_deg, elbow_angle, features_to_dict, window_features
from src.pose.landmarks import PoseFrame


def test_angle_deg_right_angle_and_straight():
    assert angle_deg(np.array([1., 0]), np.array([0., 0]), np.array([0., 1])) == pytest.approx(90)
    assert angle_deg(np.array([-1., 0]), np.array([0., 0]), np.array([1., 0])) == pytest.approx(180)


def test_aspect_ratio_correction_keeps_angles():
    xy = np.zeros((33, 2)); vis = np.ones(33)
    # iso coords: shoulder(0,0) elbow(0,.2) wrist(.2,.2) -> 90 degrees
    aspect = 1.778
    for idx, (x, y) in {11: (0.5, .3), 13: (0.5, .5), 15: (0.7, .5), 23: (0.5, .7)}.items():
        xy[idx] = (x / aspect, y)
    arms, _ = PoseFrame(xy, vis, aspect).arm_arrays()
    assert float(elbow_angle(arms[0])) == pytest.approx(90, abs=1e-6)


def _kp(T=20):
    kp = np.zeros((T, 4, 2))
    kp[:, 0] = (0, 0); kp[:, 3] = (0, 1); kp[:, 1] = (0, 0.7)
    ang = np.radians(np.linspace(170, 40, T))
    kp[:, 2, 0] = np.sin(ang) * 0.6; kp[:, 2, 1] = 0.7 + np.cos(ang) * -0.6 * -1
    return kp


def test_feature_vector_shape_and_names():
    kp = _kp(); t = np.linspace(0, 2, len(kp))
    v = window_features(kp, t)
    assert v.shape == (len(FEATURE_NAMES),) and np.all(np.isfinite(v))
    assert set(features_to_dict(v)) == set(FEATURE_NAMES)


def test_features_scale_invariant():
    kp = _kp(); t = np.linspace(0, 2, len(kp))
    a = features_to_dict(window_features(kp, t))
    b = features_to_dict(window_features(kp * 3.0 + 5.0, t))   # different distance / position
    for k in a:
        assert a[k] == pytest.approx(b[k], rel=1e-6, abs=1e-6), k


def test_too_few_frames_rejected():
    with pytest.raises(ValueError):
        window_features(np.zeros((3, 4, 2)), np.arange(3.0))
