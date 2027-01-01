"""What the workflow calls, and what you can run yourself.

python -m src.booth.ci release 2027-03 2027-05 2027-06   ask the gate; only a yes writes release/
python -m src.booth.ci pair release                      was this model tested with this code?
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

import joblib

from src.booth import gate
from src.booth.pipeline import read_params, train
from src.booth.registry import fingerprint, write_json

CODE = ["src/booth/features.py", "src/booth/pipeline.py", "src/booth/gate.py", "requirements.lock"]


def release(first, last, month, out="release"):
    """0 published, 1 the gate said no, 2 nothing was judged."""
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)       # yesterday's yes must not be mistaken for today's
    try:
        answer = gate.main(["churn", first, last, month])
        if answer != 0:
            print("nothing published")
            return answer
        model = train(gate.answered(first, last), read_params()["C"])
    except (FileNotFoundError, ValueError) as error:
        print(f"nothing judged, nothing published: {error}")
        return 2
    out.mkdir(parents=True)
    params = read_params()
    live = train(gate.months(params["train_from"], params["train_to"]), params["C"])
    table = gate.reach(model, live, gate.answered(month, month), month)
    (out / "groups.csv").write_text("group,leavers,live,new\n" + "".join(
        f"{name},{n},{old:.2f},{new:.2f}\n" for name, n, old, new in table), encoding="utf-8", newline="\n")
    joblib.dump(model, out / "churn.joblib")
    used = sorted(p for folder in ("data/accepted", "data/labels") for p in Path(folder).glob("*.csv")
                  if first <= p.stem <= last or p.stem == month)
    write_json(out / "release.json", {
        "learnt": [first, last], "judged_on": month,
        "commit": os.environ.get("GITHUB_SHA", "not built by a workflow"),
        "model": fingerprint(out / "churn.joblib"),
        "code": {path: fingerprint(path) for path in CODE if Path(path).exists()},
        "data": {path.as_posix(): fingerprint(path) for path in used},
    })
    print(f"published {out.as_posix()}/churn.joblib")
    return 0


def pair(folder="release"):
    """0 if the model and the code here are the ones that were tested together."""
    folder = Path(folder)
    note = folder / "release.json"
    if not note.exists():
        print(f"no {note.as_posix()}: nothing to compare")
        return 2
    tested = json.loads(note.read_text(encoding="utf-8"))
    same = True
    for path, mark in {(folder / "churn.joblib").as_posix(): tested["model"], **tested["code"]}.items():
        now = fingerprint(path) if Path(path).exists() else None
        print(f"{'ok     ' if now == mark else 'CHANGED'} {path}")
        same = same and now == mark
    print("tested together" if same else "NOT the pair that was tested")
    return 0 if same else 1


def main(args):
    if args[:1] == ["release"] and len(args) == 4 and all(re.fullmatch(r"\d{4}-\d{2}", a) for a in args[1:]):
        return release(*args[1:])
    if args[:1] == ["pair"] and len(args) <= 2:
        return pair(*args[1:])
    print("say what to do: release FIRST LAST TEST (months like 2027-06), or pair FOLDER")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
