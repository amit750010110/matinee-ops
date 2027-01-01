"""Check, prepare, train and score: one command, and only what changed is done again.

Run it from the project folder:
    python -m src.booth.pipeline              all four steps
    python -m src.booth.pipeline train        this step, and what it needs
"""
import hashlib
import json
import os
import pickle
import sys
from graphlib import TopologicalSorter
from pathlib import Path

import pandas as pd
from sklearn.compose import make_column_transformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.booth.checks import check
from src.booth.features import CAT, NUM, model_columns

KINDS = {"train_from": str, "train_to": str, "test_month": str, "C": float, "threshold": float}
WORK = Path("data/work")
CODE = [Path(__file__), Path(__file__).with_name("checks.py"), Path(__file__).with_name("features.py")]   # an edit here runs every step again


def read_params(path="params.yaml"):
    """Read `name: value` lines. An unknown name or a missing one stops the run."""
    found = {}
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#")[0].strip()
        if not line:
            continue
        name, _, value = line.partition(":")
        name = name.strip()
        if name not in KINDS:
            raise ValueError(f"{path} line {number}: unknown setting {name!r}")
        found[name] = KINDS[name](value.strip().strip('"'))
    missing = sorted(set(KINDS) - set(found))
    if missing:
        raise ValueError(f"{path}: missing {', '.join(missing)}")
    return found


def never_learn(path="never_learn.csv"):
    """Months a person has ruled out, with who and why. No model learns from them."""
    if not Path(path).exists():
        return set()
    return set(pd.read_csv(path, dtype=str).month)


def month_files(first, last):
    """The accepted files from first to last, in order. A month that is not there stops the run."""
    names = [f"{year}-{m:02d}" for year in (2026, 2027) for m in range(1, 13)]
    wanted = [Path("data/accepted") / f"{n}.csv" for n in names if first <= n <= last and n not in never_learn()]
    if not wanted:
        raise ValueError(f"no months from {first} to {last}")
    for path in wanted:
        if not path.exists():
            raise FileNotFoundError(f"{path.as_posix()} is not there")
    return wanted


def months(first, last):
    """The months from first to last, each with its answers. A 2027 month keeps them in data/labels."""
    parts = []
    for path in month_files(first, last):
        rows = pd.read_csv(path)
        if "cancelled" not in rows:
            labels = Path("data/labels") / path.name
            if not labels.exists():
                raise ValueError(f"{path.stem} has no answers yet ({labels.as_posix()} is missing): pick earlier months")
            rows = rows.merge(pd.read_csv(labels)[["viewer", "cancelled"]], on="viewer", how="left")
            waiting = int(rows.cancelled.isna().sum())
            if waiting:
                raise ValueError(f"{path.stem}: {waiting} viewers have no answer yet: wait, or pick earlier months")
            rows["cancelled"] = rows.cancelled.astype(int)
        parts.append(rows)
    return pd.concat(parts, ignore_index=True)


def train(rows, C):
    numbers = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
    columns = make_column_transformer((numbers, NUM), (OneHotEncoder(handle_unknown="ignore"), CAT))
    return make_pipeline(columns, LogisticRegression(C=C, max_iter=3000)).fit(model_columns(rows), rows.cancelled)


def csv_bytes(table, **more):
    return table.to_csv(index=False, lineterminator="\n", **more).encode()


def sources(p):
    return month_files(p["train_from"], p["train_to"]) + month_files(p["test_month"], p["test_month"])


def check_step(p, work):
    lines, last = [], None
    for path in sources(p):
        rows = pd.read_csv(path)
        answer, reasons, _ = check(rows, rows if last is None else last, path.stem)
        if answer not in ("accept", "warn"):
            raise ValueError(f"{path.stem}: {answer}: {'; '.join(reasons)}")
        lines.append(f"{path.stem} {answer}")
        last = rows
    return {"checked.txt": ("\n".join(lines) + "\n").encode()}


def prepare_step(p, work):
    return {"train.csv": csv_bytes(months(p["train_from"], p["train_to"])),
            "test.csv": csv_bytes(months(p["test_month"], p["test_month"]))}


def train_step(p, work):
    return {"model.pkl": pickle.dumps(train(pd.read_csv(work / "train.csv"), p["C"]))}


def score_step(p, work):
    test = pd.read_csv(work / "test.csv")
    model = pickle.loads((work / "model.pkl").read_bytes())      # only ever a file this pipeline wrote
    chance = model.predict_proba(model_columns(test))[:, 1]
    scores = csv_bytes(pd.DataFrame({"viewer": test.viewer, "chance": chance}), float_format="%.4f")
    settings = "".join(f"{name}={p[name]}\n" for name in sorted(p))
    result = {
        "trained_on": len(pd.read_csv(work / "train.csv")),
        "scored": len(test),
        "auc": round(roc_auc_score(test.cancelled, chance), 3),
        "offers": int((chance > p["threshold"]).sum()),
        "fingerprint": hashlib.sha256(settings.encode() + scores).hexdigest()[:16],
    }
    return {"scores.csv": scores, "result.json": json.dumps(result).encode()}


MONTHS = ["train_from", "train_to", "test_month"]
# name: (what it does, the steps it needs, the settings it reads, the files it reads)
STEPS = {
    "check": (check_step, [], MONTHS, lambda p, w: sources(p)),
    "prepare": (prepare_step, ["check"], MONTHS, lambda p, w: sources(p) + [w / "checked.txt"]),
    "train": (train_step, ["prepare"], ["C"], lambda p, w: [w / "train.csv"]),
    "score": (score_step, ["train"], list(KINDS), lambda p, w: [w / "model.pkl", w / "test.csv"]),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def key(name, params, work):
    _, _, settings, inputs = STEPS[name]
    parts = [name] + [f"{s}={params[s]}" for s in settings]
    parts += [digest(path) for path in CODE + inputs(params, work)]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def write(path, data):
    """All of the file or none of it: write beside it, then rename over it."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def do_step(name, params, work):
    """Run one step unless its key and its files are as it left them. True if it ran."""
    note = work / f"{name}.done.json"
    now = key(name, params, work)
    if note.exists():
        then = json.loads(note.read_text(encoding="utf-8"))
        if then["key"] == now and all((work / f).exists() and digest(work / f) == h for f, h in then["outputs"].items()):
            return False
        note.unlink()                                   # from here on, this step counts as not done
    outputs = {}
    for file, data in STEPS[name][0](params, work).items():
        write(work / file, data)
        outputs[file] = hashlib.sha256(data).hexdigest()
    write(note, json.dumps({"key": now, "outputs": outputs}).encode())   # the note goes last
    return True


def run(params, wanted=tuple(STEPS), work=WORK):
    """Do the wanted steps and the ones they need, in order. Returns what ran and, after score, the result."""
    if not wanted:
        raise ValueError("no steps to run")
    unknown = sorted(set(wanted) - set(STEPS))
    if unknown:
        raise ValueError(f"unknown step: {', '.join(unknown)}")
    graph, todo = {}, list(wanted)          # only the wanted steps and what they need
    while todo:
        name = todo.pop()
        graph[name] = STEPS[name][1]
        todo += graph[name]
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    try:
        lock = (work / "lock").open("x")                # "x" fails if the file is already there
    except FileExistsError:
        raise RuntimeError(f"{(work / 'lock').as_posix()} exists: another run is going, or one was killed") from None
    try:
        done = {name: do_step(name, params, work) for name in TopologicalSorter(graph).static_order()}
        result = json.loads((work / "result.json").read_text(encoding="utf-8")) if "score" in done else {}
        return {"steps": done, **result}
    finally:
        lock.close()
        (work / "lock").unlink()


def main():
    result = run(read_params(), sys.argv[1:] or tuple(STEPS))
    for name, ran in result.pop("steps").items():
        print(f"{name:12} {'ran' if ran else 'skipped, nothing changed'}")
    for name, value in result.items():
        print(f"{name:12} {value}")


if __name__ == "__main__":
    main()
