import numpy as np

from src.training.dataset import build_feature_table, load_annotations, subject_split
from src.training.synthetic import generate_dataset
from src.training.train import main as train_main


def test_subject_split_has_no_leakage():
    subj = np.array([f"S{i % 20}" for i in range(400)])
    s = subject_split(subj, 1)
    sets = [set(v) for v in s.values()]
    assert not (sets[0] & sets[1]) and not (sets[0] & sets[2]) and not (sets[1] & sets[2])
    assert len(sets[0]) == 14 and len(sets[1]) + len(sets[2]) == 6


def test_dataset_and_training_smoke(tmp_path, cfg):
    generate_dataset(tmp_path, n_subjects=14, sessions_per_subject=1, reps_per_session=6, seed=3)
    (tmp_path / "processed").mkdir(exist_ok=True)
    table = build_feature_table(load_annotations(tmp_path / "annotations" / "annotations.jsonl"), tmp_path, cfg)
    assert table["X"].shape[0] >= 75 and table["Y"].shape[1] == 4
    out, rep = tmp_path / "m", tmp_path / "r"
    train_main(["--data-dir", str(tmp_path), "--out", str(out), "--reports", str(rep)])
    assert (out / "model.joblib").exists() and (out / "model_metadata.json").exists() and (rep / "model_comparison.json").exists()
