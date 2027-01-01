"""Who gets which version of the churn model, and the way back.

    python -m src.booth.router try 2027-03 2027-05 2027-06 ira "why"    past the gate, then shadow
      ... then: waive "groups" daniel "why"                    a second person overrules one check, in writing
    python -m src.booth.router step ira "why"                   the next share: 1, 5, 25, 100
    python -m src.booth.router answer 2027-06                   answer a month; stops by itself
    python -m src.booth.router stop ira "why"                   the way back, then a look
    python -m src.booth.router switch rule ira "why"            model | rule | none
    python -m src.booth.router status
"""
import contextlib, csv, hashlib, json, os, sys
from pathlib import Path

import joblib
import pandas as pd

from src.booth import gate, registry
from src.booth.features import model_columns
from src.booth.pipeline import never_learn, read_params, train

HOME = Path("models/churn")
STEPS = [0, 1, 5, 25, 100]      # 0 is shadow
ENOUGH = 100                    # challenger answers before anyone says "ok"
LIMIT = 0.20                    # share of all viewers offered a free week
AWAY = 21                       # the rule: offer to anyone away this many days


def bucket(viewer):
    """0 to 99, the same on every machine and every day. Python's hash() is not."""
    return int(hashlib.sha256(f"churn:{viewer}".encode()).hexdigest()[:8], 16) % 100


def state():
    path = HOME / "router.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"challenger": None, "share": 0}


def mode():
    """The kill switch. A file that is missing or damaged means the rule, never the model."""
    try:
        found = json.loads((HOME / "switch.json").read_text(encoding="utf-8"))["mode"]
    except (OSError, ValueError, KeyError, TypeError):
        return "rule"
    return found if found in ("model", "rule", "none") else "rule"


def log(what, who, why):
    path = Path("reports/router.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    first = not path.exists()
    with path.open("a", encoding="utf-8", newline="\n") as out:
        rows = csv.writer(out, lineterminator="\n")
        if first:
            rows.writerow(["what", "who", "why"])
        rows.writerow([what, who, why])


@contextlib.contextmanager
def alone(who, why):
    """One change at a time, and always with a name and a reason."""
    if not who.strip() or not why.strip():
        raise ValueError("a change needs a person and a reason")
    lock = HOME / "router.lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError(f"somebody else is changing the router; if nobody is, delete {lock.as_posix()}") from None
    try:
        yield
    finally:
        os.close(handle)
        os.remove(lock)


def load(version):
    """The model and its threshold, only if the file is the one that was recorded."""
    entry = registry.record("churn", version)
    (path, mark), = entry["files"].items()
    if not Path(path).exists() or registry.fingerprint(path) != mark:
        raise ValueError(f"churn {version}: its model file is gone or changed")
    registry.same_features(version)
    return joblib.load(path), entry["settings"]["threshold"]


def offers(version, rows):
    model, threshold = load(version)
    return model.predict_proba(model_columns(rows))[:, 1] > threshold


def start(first, last, month, who, why, waiver=()):
    """Train a challenger. If the gate says yes on the test month, register it and let it watch in shadow.
    waiver: (check, who, why), a second person's written overruling of one check. The gate decides if it may."""
    with alone(who, why):
        if state()["challenger"] is not None:
            raise ValueError(f"version {state()['challenger']} is still out: step it up or stop it first")
        if gate.main(["churn", first, last, month] + (["waive", *waiver] if waiver else [])) != 0:
            raise ValueError("no yes from the gate, so nothing goes out")
        params = read_params()
        path = HOME / "challenger.joblib"
        joblib.dump(train(gate.answered(first, last), params["C"]), path)
        kept = path.with_name(f"{registry.fingerprint(path)}.joblib")
        os.replace(path, kept)
        used = sorted(p for folder in ("data/accepted", "data/labels") for p in Path(folder).glob("*.csv")
                      if first <= p.stem <= last and p.stem not in never_learn())
        version = registry.register("churn", who, why, [kept], used,
                                    code=registry.fingerprint("src/booth/pipeline.py"),
                                    features=registry.fingerprint("src/booth/features.py"),
                                    settings={"C": params["C"], "threshold": params["threshold"]})
        registry.write_json(HOME / "router.json", {"challenger": version, "share": 0})
        log(f"version {version} in shadow", who, why)
    return version


def step(who, why, expected):
    """One step up, from the share the caller saw. At 100 the registry moves live."""
    with alone(who, why):
        now = state()
        if now["challenger"] is None:
            raise ValueError("no challenger is out: start one with router try")
        if now["share"] != expected:
            raise ValueError(f"the router is at {now}, not at {expected}% as you saw it")
        share = STEPS[STEPS.index(now["share"]) + 1]
        if share == 100:
            registry.move("churn", now["challenger"], who, why, expected=registry.live("churn"))
            now = {"challenger": None, "share": 0}
        else:
            now["share"] = share
        registry.write_json(HOME / "router.json", now)
        log(f"share {share}%", who, why)
    return share


def answer(rows):
    """One row for each viewer: offered or not, and by whom. A shadow offers nothing."""
    out = pd.DataFrame({"viewer": rows.viewer, "offer": False, "by": "none"})
    how = mode()
    if how == "rule":
        return out.assign(offer=(rows.days_since_visit >= AWAY).to_numpy(), by="rule")
    if how == "none":
        return out
    now, champion = state(), registry.live("churn")
    if champion is None:
        raise ValueError("no churn version is live")
    if not len(rows):
        return out
    out = out.assign(offer=offers(champion, rows), by=str(champion))
    if now["challenger"] is None:
        return out
    new = rows.viewer.map(bucket) < now["share"]
    tried = rows if now["share"] == 0 else rows[new]
    try:
        second = offers(now["challenger"], tried)
    except Exception as error:                      # the viewer keeps the champion's answer
        out.attrs["failed"] = f"{type(error).__name__}: {error}"
        return out
    if now["share"] == 0:
        out.attrs["differ"] = int((second != out.offer).sum())
    else:
        out.loc[new, "offer"] = second
        out.loc[new, "by"] = str(now["challenger"])
    return out


def judge(out, now):
    """stop, wait or ok. Harm stops a release at any share; too few answers is never ok."""
    if "failed" in out.attrs:
        return "stop", f"the challenger failed: {out.attrs['failed']}"
    if len(out) < ENOUGH:
        return "wait", f"only {len(out)} answers in all, {ENOUGH} needed"
    if out.offer.mean() > LIMIT:                   # harm to viewers counts, whoever caused it
        return "stop", f"{out.offer.mean():.0%} of all viewers get an offer, the limit is {LIMIT:.0%}"
    seen = int((out.by == str(now["challenger"])).sum()) if now["share"] else len(out)
    if seen < ENOUGH:
        return "wait", f"only {seen} answers from the challenger, {ENOUGH} needed"
    return "ok", f"{seen} challenger answers, {out.offer.mean():.0%} of all viewers offered"


def watch(rows):
    """Answer these viewers; stop the challenger by itself if the rule says so."""
    now, out = state(), answer(rows)
    if now["challenger"] is None or mode() != "model":
        return out, "no challenger" if mode() == "model" else f"the switch is on {mode()}"
    verdict, words = judge(out, now)
    if verdict == "stop":
        return answer_after_stop(rows, words)
    return out, f"{verdict}: {words}"


def answer_after_stop(rows, words):
    result = stop("router", f"automatic stop: {words}", rows.head(200))
    out = answer(rows)
    if out.offer.mean() > LIMIT:                   # stopping the challenger did not cure it
        result += f", but {out.offer.mean():.0%} are still offered: look at the file"
    return out, f"stop: {words}; {result}"


def stop(who, why, sample):
    """The way back. It says "complete" only after looking at who really answers."""
    with alone(who, why):
        now = state()
        if now["challenger"] is not None:          # a canary or a shadow: live never moved
            registry.write_json(HOME / "router.json", {"challenger": None, "share": 0})
            wanted = registry.live("churn")
        else:
            if not (HOME / "moves.csv").exists():
                raise ValueError("nothing was ever live in this copy, so there is no way back")
            moves = pd.read_csv(HOME / "moves.csv")
            wanted = moves["from"].iloc[-1]
            if pd.isna(wanted):
                raise ValueError("there is no earlier live version")
            wanted = int(wanted)
            if wanted > registry.live("churn"):    # pressed twice: this would bring the bad one back
                raise ValueError("the last move already went back; name a version with registry promote")
            try:
                load(wanted)                       # look before you move
            except (OSError, ValueError) as error:
                registry.write_json(HOME / "switch.json", {"mode": "rule"})
                log("NOT rolled back, switch on rule", who, str(error))
                return f"NOT rolled back ({error}); the switch is on rule"
            registry.back("churn", who, why)
        if mode() != "model":
            done = f"live is {wanted}, and the switch is on {mode()}: no model answers"
        else:
            seen = set(answer(sample)["by"])
            done = "rollback complete" if seen == {str(wanted)} else f"NOT rolled back: {sorted(seen)} still answer"
        log(done, who, why)
    return done


def switch(to, who, why):
    if to not in ("model", "rule", "none"):
        raise ValueError("the switch has three places: model, rule, none")
    with alone(who, why):
        registry.write_json(HOME / "switch.json", {"mode": to})
        log(f"switch {to}", who, why)


def main(args):
    command, rest = (args[0], args[1:]) if args else ("help", [])
    try:
        if command == "try":
            waiver = rest[6:] if len(rest) == 9 and rest[5] == "waive" else ()
            print("version", start(*(rest[:5] if waiver else rest), waiver=waiver), "is in shadow")
        elif command == "step":
            print("share", step(*rest, expected=state()["share"]))
        elif command == "answer":
            rows = pd.read_csv(f"data/accepted/{rest[0]}.csv")
            out, words = watch(rows)
            print(f"{len(out)} answers, {int(out.offer.sum())} offers, by {out['by'].value_counts().to_dict()}")
            print(words)
        elif command == "stop":
            print(stop(*rest, pd.read_csv("data/accepted/2027-06.csv").head(200)))
        elif command == "switch":
            switch(*rest)
            print("switch", mode())
        elif command == "status":
            print(f"switch {mode()}, live {registry.live('churn')}, router {state()}")
        else:
            print(__doc__)
            return 2
    except (ValueError, TypeError, FileNotFoundError) as error:
        print(f"refused: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
