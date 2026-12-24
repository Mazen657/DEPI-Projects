import numpy as np
import pytest

from src.config import load_config
from src.pose.landmarks import PoseFrame
from src.training.synthetic import generate_session, make_subject


@pytest.fixture(scope="session")
def cfg():
    return load_config()


def make_session(seed=1, errors=None, n=6, fps=15):
    rng = np.random.default_rng(seed)
    return generate_session(rng, make_subject(rng, seed), rep_errors=errors if errors is not None else [[] for _ in range(n)], fps=fps)


def poses(sess):
    return [(PoseFrame(sess["xy"][i], sess["vis"][i], sess["aspect"]), float(sess["t"][i])) for i in range(len(sess["t"]))]


def run(pipe, sess):
    return [pipe.process_pose(p, t) for p, t in poses(sess)]
