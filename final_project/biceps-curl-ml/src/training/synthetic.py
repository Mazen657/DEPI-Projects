"""Physically-parameterised synthetic landmark generator.

Why it exists: the public Kaggle gym-video dataset only has an exercise label, not form-error labels, and real
annotated recordings are not available at build time. This generator produces multi-rep sessions with known
per-rep error labels in exactly the same on-disk format as real extracted landmarks, so the whole
train/evaluate/serve path can be exercised end to end. Replace/augment it with real annotated data before
trusting the numbers (see docs/DATASET.md).

    python -m src.training.synthetic --out data --subjects 60
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from src.pose.landmarks import ARM_INDICES, NUM_LANDMARKS

ERRORS = ["elbow_drift", "body_swing", "incomplete_rom", "excessive_speed"]


def _sm(u):
    return 0.5 * (1 - np.cos(np.pi * np.clip(u, 0, 1)))


def make_subject(rng: np.random.Generator, sid: int) -> dict:
    return {
        "id": sid, "L": rng.uniform(0.2, 0.3), "upper": rng.uniform(0.7, 0.85), "fore": rng.uniform(0.75, 0.95),
        "noise": rng.uniform(0.0015, 0.004), "side": str(rng.choice(["left", "right"])), "facing": float(rng.choice([-1, 1])),
        "aspect": float(rng.choice([0.5625, 0.75, 1.333, 1.778])), "a0": rng.uniform(-0.03, 0.03),
    }


def draw_rep_errors(rng: np.random.Generator) -> list[str]:
    n = rng.choice([0, 1, 2, 3], p=[0.40, 0.40, 0.15, 0.05])
    return sorted(rng.choice(ERRORS, size=n, replace=False).tolist()) if n else []


def generate_session(rng: np.random.Generator, subj: dict, n_reps: int = 8, rep_errors: list | None = None,
                     fps: float | None = None) -> dict:
    fps = fps or rng.uniform(12, 20)
    errs = rep_errors if rep_errors is not None else [draw_rep_errors(rng) for _ in range(n_reps)]
    n_reps = len(errs)
    E = rng.uniform(158, 175, size=n_reps + 1)                     # extension angle at rep boundaries
    flex, A, B, dc, dr, hold, rest, ext_fail = [], [], [], [], [], [], [], []
    for r, e in enumerate(errs):
        mode = rng.choice(["flex", "ext", "both"]) if "incomplete_rom" in e else None
        ef = mode in ("ext", "both")
        if ef:
            E[r] = E[r + 1] = rng.uniform(133, 150)
        ext_fail.append(ef)
        flex.append(rng.uniform(75, 110) if mode in ("flex", "both") else rng.uniform(35, 60))
        A.append(rng.uniform(0.40, 0.80) if "elbow_drift" in e else rng.uniform(0.02, 0.14))
        B.append(rng.uniform(0.18, 0.40) if "body_swing" in e else rng.uniform(0.0, 0.04))
        if "excessive_speed" in e:
            dc.append(rng.uniform(0.4, 0.75)); dr.append(rng.uniform(0.4, 0.75)); hold.append(rng.uniform(0, 0.1))
        else:
            dc.append(rng.uniform(1.0, 2.2)); dr.append(rng.uniform(1.0, 2.2)); hold.append(rng.uniform(0, 0.4))
        rest.append(rng.uniform(0.3, 1.2))
    t_cur = rng.uniform(0.8, 1.2)
    starts, ends = [], []
    for r in range(n_reps):
        starts.append(t_cur)
        t_cur += dc[r] + hold[r] + dr[r]
        ends.append(t_cur)
        t_cur += rest[r]
    total = t_cur + 0.8

    base = np.arange(0, total, 1.0 / fps)
    t = base + rng.normal(0, 0.08 / fps, size=len(base))   # timestamp jitter
    t = np.sort(t[rng.random(len(t)) > 0.02])      # ~2% dropped frames
    t = t - t.min()   # session time starts at 0 (shift is < 1 frame)

    theta = np.full(len(t), E[0])
    a = np.full(len(t), subj["a0"])
    psi = np.zeros(len(t))
    for r in range(n_reps):
        theta[t >= ends[r]] = E[r + 1]
    for r in range(n_reps):
        s, e = starts[r], ends[r]
        c_end, h_end = s + dc[r], s + dc[r] + hold[r]
        m1, m2, m3 = (t >= s) & (t < c_end), (t >= c_end) & (t < h_end), (t >= h_end) & (t < e)
        p1, p3 = _sm((t[m1] - s) / dc[r]), 1 - _sm((t[m3] - h_end) / dr[r])
        theta[m1] = E[r] - (E[r] - flex[r]) * p1
        theta[m2] = flex[r]
        theta[m3] = flex[r] + (E[r + 1] - flex[r]) * (1 - p3)
        prog = np.zeros(len(t)); prog[m1] = p1; prog[m2] = 1.0; prog[m3] = p3
        mm = (t >= s) & (t < e)
        a[mm] += A[r] * prog[mm]
        psi[mm] += B[r] * np.sin(np.pi * (t[mm] - s) / (e - s))

    f, L = subj["facing"], subj["L"]
    hip = np.array([rng.uniform(0.35, 0.65) * subj["aspect"], rng.uniform(0.5, 0.62)])
    d = np.stack([-f * np.sin(psi), np.cos(psi)], -1)         # shoulder -> hip unit vector
    p = np.stack([f * np.cos(psi), np.sin(psi)], -1)          # forward unit vector (perpendicular)
    hipp = np.tile(hip, (len(t), 1))
    shoulder = hipp - L * d
    u = np.cos(a)[:, None] * d + np.sin(a)[:, None] * p
    elbow = shoulder + subj["upper"] * L * u
    phi = np.radians(180.0 - theta)
    w = np.cos(a + phi)[:, None] * d + np.sin(a + phi)[:, None] * p
    wrist = elbow + subj["fore"] * L * w
    joints = np.stack([shoulder, elbow, wrist, hipp], axis=1)   # (T,4,2) isotropic
    joints = joints + rng.normal(0, subj["noise"], joints.shape)

    xy = np.zeros((len(t), NUM_LANDMARKS, 2), dtype=np.float32)
    vis = np.zeros((len(t), NUM_LANDMARKS), dtype=np.float32)
    main, other = ARM_INDICES[subj["side"]], ARM_INDICES["left" if subj["side"] == "right" else "right"]
    for j in range(4):
        xy[:, main[j]] = joints[:, j]
        vis[:, main[j]] = rng.uniform(0.85, 1.0, len(t))
        xy[:, other[j]] = joints[:, j] + np.array([0.02, 0.0]) + rng.normal(0, 0.003, (len(t), 2))
        vis[:, other[j]] = rng.uniform(0.05, 0.4, len(t))
    xy[..., 0] /= subj["aspect"]                                # back to normalised image coords
    reps = []
    for r in range(n_reps):
        reps.append({"start": float(starts[r]), "end": float(ends[r]), "errors": errs[r]})
    return {"t": t, "xy": xy, "vis": vis, "aspect": subj["aspect"], "reps": reps, "side": subj["side"]}


def generate_dataset(out_dir: str | Path, n_subjects: int = 60, sessions_per_subject: int = 2,
                     reps_per_session: int = 8, seed: int = 0) -> dict:
    out = Path(out_dir)
    (out / "landmarks").mkdir(parents=True, exist_ok=True)
    (out / "annotations").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    rows = []
    for sid in range(n_subjects):
        subj = make_subject(rng, sid)
        for k in range(sessions_per_subject):
            vid = f"syn_s{sid:03d}_v{k}"
            sess = generate_session(rng, subj, reps_per_session)
            np.savez_compressed(out / "landmarks" / f"{vid}.npz", t=sess["t"], xy=sess["xy"], vis=sess["vis"],
                                aspect=np.float32(sess["aspect"]))
            for i, rep in enumerate(sess["reps"]):
                errs = rep["errors"]
                rows.append({"video_id": vid, "subject_id": f"S{sid:03d}", "exercise": "biceps_curl", "rep_id": i + 1,
                             "start": round(rep["start"], 3), "end": round(rep["end"], 3),
                             "label": errs[0] if errs else "correct", "errors": errs, "camera_view": "side",
                             "landmarks": f"{vid}.npz", "synthetic": True})
    ann = out / "annotations" / "annotations.jsonl"
    ann.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return {"annotations": str(ann), "reps": len(rows), "subjects": n_subjects}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--subjects", type=int, default=60)
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--reps", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    print(generate_dataset(a.out, a.subjects, a.sessions, a.reps, a.seed))


if __name__ == "__main__":
    main()
