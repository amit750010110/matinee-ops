"""Which versions exist, which one is live, who said so, and what each was made from.

Plain files, one folder per model: versions/<n>.json (written once, never changed), live.json and moves.csv.

Commands (python -m src.booth.registry ...):  register  |  promote churn 1 ira "why"  |  back churn ira "why"
                                              predict 2027-01  |  trace 2027-01 V210001
"""
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

import joblib
import pandas as pd

from src.booth.pipeline import CAT, NUM, months, read_params, train

MODELS = Path("models")


def fingerprint(path):
    """A short SHA-256 of the file. In text files, Windows line endings count the same as Unix ones."""
    data = Path(path).read_bytes()
    if Path(path).suffix in (".csv", ".py"):
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:12]


def write_json(path, value):
    """Write beside the file, then rename: a reader sees the old file or the new one, never half."""
    side = path.with_suffix(".tmp")
    side.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(side, path)


def record(name, version):
    return json.loads((MODELS / name / "versions" / f"{version}.json").read_text(encoding="utf-8"))


def live(name):
    path = MODELS / name / "live.json"
    return json.loads(path.read_text(encoding="utf-8"))["version"] if path.exists() else None


def register(name, who, why, files, data=(), **extra):
    """Keep a new version: the fingerprints of its files and of the data that made it."""
    folder = MODELS / name / "versions"
    folder.mkdir(parents=True, exist_ok=True)
    version = 1 + max((int(p.stem) for p in folder.glob("*.json")), default=0)
    entry = {"version": version, "who": who, "why": why,
             "files": {Path(f).as_posix(): fingerprint(f) for f in files},
             "data": {Path(f).as_posix(): fingerprint(f) for f in data}, **extra}
    with open(folder / f"{version}.json", "x", encoding="utf-8", newline="\n") as out:    # "x": never overwrite
        json.dump(entry, out, indent=2)
    return version


def move(name, to, who, why, expected):
    """Point `live` at version `to`, only if it still points where the caller saw it."""
    if not who.strip() or not why.strip():
        raise ValueError("a move needs a person and a reason")
    entry = record(name, to)                                     # no such version: FileNotFoundError
    if entry.get("blocked"):
        raise ValueError(f"{name} {to} may not go live: {entry['blocked']}")
    lock = MODELS / name / "live.lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)     # fails if someone else is moving it
    except FileExistsError:
        raise ValueError(f"{name} is being moved; if nobody is, a move died: delete {lock.as_posix()}") from None
    try:
        now = live(name)
        if now != expected:
            raise ValueError(f"live is {now}, not {expected} as you saw it: look again")
        write_json(MODELS / name / "live.json", {"version": to})
        log = MODELS / name / "moves.csv"
        first = not log.exists()
        with log.open("a", encoding="utf-8", newline="\n") as out:
            rows = csv.writer(out, lineterminator="\n")      # it quotes a reason that holds a comma or a quote
            if first:
                rows.writerow(["from", "to", "who", "why"])
            rows.writerow([now, to, who, why])
    finally:
        os.close(handle)
        os.remove(lock)


def back(name, who, why):
    """Return to the version that was live before the last move."""
    moves = pd.read_csv(MODELS / name / "moves.csv")
    before = moves["from"].iloc[-1]
    if pd.isna(before):
        raise ValueError(f"{name} has no earlier live version")
    move(name, int(before), who, why, expected=live(name))


def register_churn(who, why):
    params = read_params()
    model = train(months(params["train_from"], params["train_to"]), params["C"])
    path = MODELS / "churn" / "model.joblib"
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)
    kept = path.with_name(f"{fingerprint(path)}.joblib")       # named by its content: never overwritten
    os.replace(path, kept)
    used = sorted(p for p in Path("data/accepted").glob("*.csv")
                  if params["train_from"] <= p.stem <= params["train_to"])
    return register("churn", who, why, [kept], used, code=fingerprint("src/booth/pipeline.py"),
                    settings={"C": params["C"], "threshold": params["threshold"]})


def predict(month):
    """Score a month with the live churn model and note which version said what."""
    version = live("churn")
    if version is None:
        raise ValueError("no churn version is live: promote one first")
    entry = record("churn", version)
    (path, mark), = entry["files"].items()
    if fingerprint(path) != mark:                       # never load a file that is not the one recorded
        raise ValueError(f"{path} has changed since it was registered")
    source = Path("data/accepted") / f"{month}.csv"
    rows = pd.read_csv(source)
    chance = joblib.load(path).predict_proba(rows[NUM + CAT])[:, 1]
    out = Path("reports/predictions")
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"viewer": rows.viewer, "chance": chance.round(3), "version": version}).to_csv(
        out / f"{month}.csv", index=False, lineterminator="\n")
    write_json(out / f"{month}.json", {"version": version, "input": {source.as_posix(): fingerprint(source)}})
    return int((chance > entry["settings"]["threshold"]).sum())


def trace(month, viewer):
    """From one prediction back to the model, the code, the data and the person."""
    rows = pd.read_csv(f"reports/predictions/{month}.csv").set_index("viewer")
    if viewer not in rows.index:
        raise ValueError(f"no prediction for {viewer} in {month}")
    made = rows.loc[viewer]
    note = json.loads(Path(f"reports/predictions/{month}.json").read_text(encoding="utf-8"))
    entry = record("churn", int(made.version))
    lines = [f"{viewer}: chance {made.chance:.3f}, churn version {int(made.version)}",
             f"registered by {entry['who']}: {entry['why']}",
             f"code {entry['code']}, settings {entry['settings']}"]
    for path, mark in {**entry["data"], **note["input"]}.items():
        now = fingerprint(path) if Path(path).exists() else None
        lines.append(f"{'ok     ' if now == mark else 'CHANGED'} {path} {mark}")
    return lines


if __name__ == "__main__":
    command, *args = sys.argv[1:] or ["help"]
    try:
        if command == "register":
            print("churn version", register_churn("ira", "the model from params.yaml"))
        elif command == "promote":
            move(args[0], int(args[1]), args[2], args[3], expected=live(args[0]))
            print(f"{args[0]}: live is version {live(args[0])}")
        elif command == "back":
            back(*args)
            print(f"{args[0]}: live is version {live(args[0])}")
        elif command == "predict":
            print(predict(args[0]), "offers")
        elif command == "trace":
            print("\n".join(trace(*args)))
        else:
            sys.exit(__doc__)
    except (ValueError, FileNotFoundError) as error:
        sys.exit(f"refused: {error}")
