"""Smoke test the portable core, optionally reproduce the five transfer091 fits."""
import argparse
import csv
from hashlib import sha256
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import microai as ai
from microai import np


def check(condition, message):
    if not condition:
        raise ValueError(message)


def smoke():
    rows = np.random.default_rng(42).random((128, 32), dtype=np.float32)
    rows[:, 0] = .6
    rows[:, 3] = .05
    rows[:, 27] = 0
    rows[0, 3] = .10
    rows[1, 0] = .15
    a = rows[:, :28]
    teacher = ai.fit(520, a, steps=6)
    teachers = (teacher, teacher)
    x, step, err, scale = ai.dataset(32013, rows)
    check(x.shape == (126, 12), "candidate gate")
    _, _, target, risk = ai.dataset(32013, rows, teachers)
    vote = ai.predict(teacher, rows[2:, :16])
    np.testing.assert_array_equal(risk, scale)
    np.testing.assert_allclose(target, .25 * err - .75 * vote[:, None] * step)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "weights.json"
        for mode, count in zip(ai.HEADS, (17, 9, 9, 13, 57)):
            source = rows if mode in (31012, 32013) else a
            params = ai.fit(mode, source, teachers if mode != 520 else None, steps=12)
            check(sum(v.size for v in params.values()) == count, "parameter count")
            path.write_bytes(ai.encode(params))
            shader = ai.export(mode, ai.load(mode, path))
            check(shader == ai.export(mode, params) and b"FRAYXEL_SCORE" not in shader, "export")
            scores = ai.predict(params, ai.dataset(mode, source)[0])
            check(((scores >= 0) & (scores <= 1)).all(), "score bounds")
    print("Passed gate, distillation, risk weights and five round trips.")


def records(name, table):
    with ZipFile(Path(__file__).resolve().parents[1] / name / "records.zip") as z:
        return list(csv.DictReader(z.read(f"results/{table}.csv").decode().splitlines()))


def replay(cache):
    def samples(late):
        if late:
            rows = records("student091", "signals")
            path = cache / "frayxel-student091/signal"
            gap, key, prefix = "n", "digest", ""
        else:
            rows = records("holdout091", "samples")
            path = cache / "frayxel-holdout091/samples"
            gap, key, prefix = "gap", "glyph_sha", "glyph-"
        batches = []
        for r in rows:
            if r[gap] == "2":
                f = path / (prefix + r["item"] + ".npy")
                a = np.load(f, allow_pickle=False)
                check(sha256(a).hexdigest() == r[key], f"Sample mismatch in {f}")
                batches.append(a)
        check(len(batches) == 282, "training windows")
        return np.concatenate(batches)

    folder = cache / "frayxel-visibility091"
    if (folder / "practice/set-heldSynth").is_dir():
        folder /= "practice/set-heldSynth"
    synthetic = ai.load(520, folder / "visibility_520.json")
    tables = (samples(False), samples(True))
    refs = {int(r["mode"]): r for r in records("transfer091", "fit")}
    teachers = None
    for mode in ai.HEADS:
        ref = refs[{31012: 31006, 32013: 32007}.get(mode, mode)]
        if teachers:
            for name, p in zip(("teacher_s", "teacher_r"), teachers):
                check(sha256(ai.score_hlsl(520, p).encode()).hexdigest() == ref[name], name)
        p = ai.fit(mode, tables[mode in (31012, 32013)], teachers)
        check(sha256(ai.encode(p)).hexdigest() == ref["json"], f"Weight mismatch in {mode}")
        check(sha256(ai.score_hlsl(mode, p).encode()).hexdigest() == ref["score"], f"HLSL mismatch in {mode}")
        print(f"{mode} matched transfer091 weights and score function.")
        if mode == 520:
            teachers = synthetic, p


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Replay from the local .test-tmp directory")
    args = parser.parse_args()
    smoke()
    if args.cache:
        replay(args.cache)
