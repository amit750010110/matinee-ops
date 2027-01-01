"""When to train again, on which months, and who to wake when it cannot.

    python -m src.booth.retrain run 2027-06-15 ira "monthly"    decide; if yes, a challenger goes to shadow
    python -m src.booth.retrain age 2027-06-15                  what the live model's age costs

It never moves live. The exit code says what happened: 0 fine, 2 the gate said no, 3 a person is needed.
"""
import contextlib, csv, os, re, sys
from datetime import date
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score

from src.booth import gate, registry, router
from src.booth.checks import check
from src.booth.pipeline import never_learn, read_params, train

LOG = Path("reports/retrain.csv")
WINDOW = 6          # months to learn from
MAX_AGE = 6         # months between the last month learnt and today; older and a person is called
PATIENCE = 3        # this many noes in a row and a person is called


def month_rows(month):
    return pd.read_csv(Path("data/accepted") / f"{month}.csv")


def answered_by(month, today):
    """Was every answer for this month in by today?"""
    rows = month_rows(month)
    if "cancelled" in rows:                       # 2026: history, the answers are in the file
        return True
    path = Path("data/labels") / f"{month}.csv"
    if not path.exists():
        return False
    labels = pd.read_csv(path)
    return set(rows.viewer) <= set(labels[labels.known_on <= today].viewer)


def usable(today):
    """Accepted months we may learn from or judge on, as known on that day."""
    names = sorted(p.stem for p in Path("data/accepted").glob("*.csv"))
    return [m for m in names if m not in never_learn() and answered_by(m, today)]


def broken(names):
    """Months in this list that today's checks would stop. Each is compared with the last good one."""
    good = [p.stem for p in sorted(Path("data/accepted").glob("*.csv"))
            if p.stem < names[0] and p.stem not in never_learn()]
    before, found = (good[-1] if good else names[0]), {}
    for month in names:
        answer, reasons, _ = check(month_rows(month), month_rows(before), month)
        if answer == "stop":
            found[month] = reasons[0]
        else:
            before = month
    return found


def learnt_months(version):
    files = registry.record("churn", version)["data"]
    return sorted(Path(f).stem for f in files if f.startswith("data/accepted/"))


def age(version, today):
    year, month = map(int, learnt_months(version)[-1].split("-"))
    return (int(today[:4]) - year) * 12 + int(today[5:7]) - month


def follow_live(version):
    """The gate compares with the months params.yaml names. Make those the live model's months."""
    first, last = learnt_months(version)[0], learnt_months(version)[-1]
    after = str(pd.Period(last) + 1)
    while after in never_learn():
        after = str(pd.Period(after) + 1)
    old = read_params()
    if (old["train_from"], old["train_to"]) == (first, last):
        return False
    text = Path("params.yaml").read_text(encoding="utf-8")
    for name, value in [("train_from", first), ("train_to", last), ("test_month", after)]:
        text, n = re.subn(rf'(?m)^({name}:\s*)"[^"]*"', rf'\g<1>"{value}"', text)
        if n != 1:
            raise ValueError(f"params.yaml: cannot find {name}")
    Path("params.yaml").write_text(text, encoding="utf-8", newline="\n")
    return True


def what_age_costs(today, window, test):
    """Score the live model and a fresh one on the newest answered month. Nothing is registered."""
    version = registry.live("churn")
    if learnt_months(version)[-1] >= test:
        return "the live model learnt from the newest month, so there is no fair comparison yet"
    rows = gate.answered(test, test)
    fresh = train(gate.answered(window[0], window[-1]), read_params()["C"])
    old = roc_auc_score(rows.cancelled, gate.chance(router.load(version)[0], rows))
    new = roc_auc_score(rows.cancelled, gate.chance(fresh, rows))
    append(Path("reports/age.csv"), ["today", "month", "live", "age", "live_auc", "fresh_auc"],
           [today, test, version, age(version, today), f"{old:.3f}", f"{new:.3f}"])
    return f"on {test}: live (version {version}) AUC {old:.3f}, a fresh model {new:.3f}"


def append(path, head, line):
    path.parent.mkdir(parents=True, exist_ok=True)
    first = not path.exists()
    with path.open("a", encoding="utf-8", newline="\n") as out:
        rows = csv.writer(out, lineterminator="\n")
        if first:
            rows.writerow(head)
        rows.writerow(line)


def history():
    return pd.read_csv(LOG, dtype=str) if LOG.exists() else pd.DataFrame(columns=["today", "test", "result"])


def noes_in_a_row(log):
    results = [r for r in log.result if r in ("shadow", "no")]
    count = 0
    while count < len(results) and results[-1 - count] == "no":
        count += 1
    return count


@contextlib.contextmanager
def alone():
    lock = Path("models/churn/retrain.lock")
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError(f"another retrain is running; if none is, delete {lock.as_posix()}") from None
    try:
        yield
    finally:
        os.close(handle)
        os.remove(lock)


def decide(today, who, why):
    """(result, words, test month). result: shadow, no, wait, nothing, person."""
    champion = registry.live("churn")
    if champion is None:
        return "person", "no churn version is live: register one and promote it", ""
    names = usable(today)
    if len(names) < WINDOW + 1:
        return "person", f"only {len(names)} answered months, {WINDOW + 1} needed", ""
    window, test = names[-WINDOW - 1:-1], names[-1]
    bad = broken(window + [test])
    if bad:
        month, reason = next(iter(bad.items()))
        return "person", f"{month} fails the checks ({reason}): fix it, or list it in never_learn.csv", test
    print(what_age_costs(today, window, test))
    waiting = router.state()["challenger"]
    if waiting is not None:
        return "wait", f"version {waiting} is still out: step it up or stop it first", test
    if test <= learnt_months(champion)[-1] or ((history().test == test) & history().result.isin(["shadow", "no"])).any():
        return "nothing", f"nothing new since last time: the newest answered month is still {test}", test
    if follow_live(champion):
        print("params.yaml now names the live model's months")
    try:
        version = router.start(window[0], window[-1], test, who, why)
    except ValueError as refused:
        if "gate" not in str(refused):
            raise
        return "no", f"the gate said no to {window[0]} to {window[-1]}, judged on {test}", test
    return "shadow", f"version {version} ({window[0]} to {window[-1]}) is in shadow", test


def run(today, who, why):
    with alone():
        try:
            result, words, test = decide(today, who, why)
        except Exception as error:                   # half-way is a failure, not a no
            result, words, test = "failed", f"{type(error).__name__}: {error}", ""
        append(LOG, ["today", "test", "result", "words"], [today, test, result, words])
        print(words)
        champion = registry.live("churn")
        old = champion is not None and age(champion, today) > MAX_AGE
        if old:
            print(f"TOO OLD: live version {champion} learnt nothing after {learnt_months(champion)[-1]}, "
                  f"{age(champion, today)} months ago (limit {MAX_AGE}). Call a person.")
        streak = noes_in_a_row(history())
        if streak >= PATIENCE:
            print(f"{streak} noes in a row. Call a person: the window, the gate or the data is wrong.")
        if old or streak >= PATIENCE or result == "person":
            return 3
        return {"no": 2, "failed": 1}.get(result, 0)


def main(args):
    command, rest = (args[0], args[1:]) if args else ("help", [])
    try:
        if command == "run" and len(rest) == 3:
            date.fromisoformat(rest[0])
            return run(*rest)
        if command == "age" and len(rest) == 1:
            date.fromisoformat(rest[0])
            names = usable(rest[0])
            print(what_age_costs(rest[0], names[-WINDOW - 1:-1], names[-1]))
            return 0
    except (ValueError, FileNotFoundError) as error:
        print(f"refused: {error}")
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
