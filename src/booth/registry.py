"""Which versions exist, which one is live, who said so, and what each was made from.

Plain files, one folder per model: versions/<n>.json (written once, never changed), live.json and moves.csv.

Commands (python -m src.booth.registry ...):  register  |  promote churn 1 ira "why"  |  back churn ira "why"
A first move to live needs a second person: approve churn 1 daniel "why" ["why there is no gate answer"]
                                              predict 2027-01  |  trace 2027-01 V210001
A prompt version is the text, the model, the settings and the tools, under models/usher-prompt/. `best` is a
second pointer, moved the same way as `live`, and it puts nothing in front of a viewer:
    prompt prompts/usher/one-line.txt "usher 1" ira "why"  |  best 1 ira "why"  |  prompts
"""
import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import joblib
import pandas as pd

from src.booth import trail
from src.booth.features import model_columns
from src.booth.pipeline import months, read_params, train

MODELS = Path("models")
TWO_PEOPLE = {"churn", "usher"}   # their answers change what a viewer gets. Names are typed: see reports/audit.md
SETTINGS = {"temperature": 0, "max_new_tokens": 120, "thinking": False}
SLOT = re.compile(r"\{\{\s*(\w+)\s*\}\}")                  # {{viewer}}


def fingerprint(path):
    """A short SHA-256 of the file. In text files, Windows line endings count the same as Unix ones."""
    data = Path(path).read_bytes()
    if Path(path).suffix in (".csv", ".py", ".txt"):
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:12]


def write_json(path, value):
    """Write beside the file, then rename: a reader sees the old file or the new one, never half."""
    side = path.with_suffix(".tmp")
    side.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(side, path)


def record(name, version):
    return json.loads((MODELS / name / "versions" / f"{version}.json").read_text(encoding="utf-8"))


def live(name, alias="live"):
    path = MODELS / name / f"{alias}.json"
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


def was_live(name):
    log = MODELS / name / "moves.csv"
    return {int(v) for v in pd.read_csv(log)["to"]} if log.exists() else set()


def gate_yes(entry):
    """The gate's last answer for the months this version learnt from, if that answer was yes. Else None."""
    months_ = sorted(Path(f).stem for f in entry["data"] if f.startswith("data/accepted/"))
    log = Path("reports/gate.csv")
    if not months_ or not log.exists():
        return None
    with open(log, encoding="utf-8", newline="") as file:
        found = [row for row in csv.DictReader(file) if row["model"].startswith(f"churn {months_[0]} to {months_[-1]} on ")]
    return f"{found[-1]['model']}: YES" if found and found[-1]["answer"] == "YES" else None


def approve(name, version, who, why, waiver=""):
    """A second person's yes, written down once. It holds for this version's record and no other."""
    entry = record(name, version)
    who = who.strip()
    if not who or not why.strip():
        raise ValueError("an approval needs a person and a reason")
    if who.casefold() == entry["who"].strip().casefold():
        raise ValueError(f"{who} registered {name} {version}: a second person must approve it")
    evidence = gate_yes(entry) or (f"waived: {waiver.strip()}" if waiver.strip() else None)
    if evidence is None:
        raise ValueError(f"the gate has no yes for {name} {version}: pass the gate, or write why not")
    path = MODELS / name / "approvals" / f"{version}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = fingerprint(MODELS / name / "versions" / f"{version}.json")
    with open(path, "x", encoding="utf-8", newline="\n") as out:
        json.dump({"by": who, "why": why, "evidence": evidence, "record": seen}, out, indent=2)
    trail.add(who, f"approved {name} {version}", why, evidence)
    return evidence


def approved(name, version):
    path = MODELS / name / "approvals" / f"{version}.json"
    seen = fingerprint(MODELS / name / "versions" / f"{version}.json")
    return path.exists() and json.loads(path.read_text(encoding="utf-8"))["record"] == seen


def move(name, to, who, why, expected, alias="live"):
    """Point `live` (or another name) at version `to`, only if it still points where the caller saw it."""
    if not who.strip() or not why.strip():
        raise ValueError("a move needs a person and a reason")
    entry = record(name, to)                                     # no such version: FileNotFoundError
    if alias == "live" and entry.get("blocked"):
        raise ValueError(f"{name} {to} may not go live: {entry['blocked']}")
    new = alias == "live" and to not in was_live(name)           # the way back needs one person, not two
    if new and name in TWO_PEOPLE and not approved(name, to):
        raise ValueError(f"{name} {to} may not go live: no second person has approved it (registry approve)")
    lock = MODELS / name / f"{alias}.lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)     # fails if someone else is moving it
    except FileExistsError:
        raise ValueError(f"{name} is being moved; if nobody is, a move died: delete {lock.as_posix()}") from None
    try:
        now = live(name, alias)
        if now != expected:
            raise ValueError(f"{alias} is {now}, not {expected} as you saw it: look again")
        write_json(MODELS / name / f"{alias}.json", {"version": to})
        log = MODELS / name / ("moves.csv" if alias == "live" else f"moves-{alias}.csv")
        first = not log.exists()
        with log.open("a", encoding="utf-8", newline="\n") as out:
            rows = csv.writer(out, lineterminator="\n")      # it quotes a reason that holds a comma or a quote
            if first:
                rows.writerow(["from", "to", "who", "why"])
            rows.writerow([now, to, who, why])
        trail.add(who, f"{name} {alias}: {now} to {to}", why)
    finally:
        os.close(handle)
        os.remove(lock)


def fill(template, values):
    """Put the values into the {{slots}}. An empty slot, or a value with no slot, stops here, not at the model."""
    wanted = set(SLOT.findall(template))
    empty = sorted(n for n in wanted if values.get(n) is None or not str(values[n]).strip())
    extra = sorted(set(values) - wanted)
    if empty or extra:
        raise ValueError(f"prompt not filled: nothing for {empty}, no slot for {extra}")
    return SLOT.sub(lambda found: str(values[found[1]]), template)


def register_prompt(who, why, file, model, settings=SETTINGS, tools=()):
    """A new version of everything the language model is asked with. The text is kept inside the record."""
    text = Path(file).read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{file} is empty")
    return register("usher-prompt", who, why, [file], text=text, model=model,
                    settings=dict(settings), tools=list(tools))


def back(name, who, why):
    """Return to the version that was live before the last move."""
    moves = pd.read_csv(MODELS / name / "moves.csv")
    before = moves["from"].iloc[-1]
    if pd.isna(before):
        raise ValueError(f"{name} has no earlier live version")
    move(name, int(before), who, why, expected=live(name))


def same_features(version):
    """A churn model is used only with the features.py it was registered with."""
    if record("churn", version).get("features") != fingerprint("src/booth/features.py"):
        raise ValueError(f"features.py has changed since churn {version} was registered: register and gate it again")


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
                    features=fingerprint("src/booth/features.py"),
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
    same_features(version)
    source = Path("data/accepted") / f"{month}.csv"
    rows = pd.read_csv(source)
    chance = joblib.load(path).predict_proba(model_columns(rows))[:, 1]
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
        elif command == "approve":
            print("approved on:", approve(args[0], int(args[1]), *args[2:5]))
        elif command == "prompt":
            print("prompt version", register_prompt(args[2], args[3], args[0], args[1]))
        elif command == "best":
            move("usher-prompt", int(args[0]), args[1], args[2], expected=live("usher-prompt", "best"), alias="best")
            print("best so far: prompt", args[0], "| live:", live("usher-prompt"))
        elif command == "prompts":
            for n in sorted(int(p.stem) for p in (MODELS / "usher-prompt/versions").glob("*.json")):
                entry = record("usher-prompt", n)
                mark = "best" if n == live("usher-prompt", "best") else ""
                print(f"{n}  {len(entry['text']):>5} characters  {entry['model']:<22} {mark:<5}{entry['why']}")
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
