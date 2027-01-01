"""May this model go out? Seven checks, each with a plain reason for a no.

python -m src.booth.gate churn 2027-03 2027-05 2027-06   train on March to May, judge on June
  ... then: waive "groups" daniel "why"                    a person overrules one check, in writing
python -m src.booth.gate columns 2026-12                 train without each column in turn
python -m src.booth.gate usher
python -m src.booth.gate rules                             do the columns obey the house rules?
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from src.booth.pipeline import CAT, NUM, months, never_learn, read_params, train

MIN_LEAVERS = 50         # fewer in the test month and no score can be trusted
HONEST = (0.67, 1.5)     # the average chance, divided by the share who really left
BEATS_RULE = 0.05        # this much better than "longest away leaves first"
NO_WORSE = -0.005        # the low end of the gap to the live model
GROUP_DROP = 0.01        # no agreed group may lose more than this
GROUP_LEAVERS = 15       # a smaller group is too shaky to judge
REACH = 0.5              # of the leavers the live model reaches in a group, a new one keeps at least this share
MAY_WAIVE = {"no worse than live", "groups", "offers by group"}
NEVER = {"viewer": "it names a person", "household": "it names a home",
         "cancel_reason": "only people who left have one", "cancelled": "it is the answer"}
TRAINED_BY = "ira"


def answered(first, last):
    """Accepted months that have their answers. A 2027 month gets them from data/labels."""
    parts = []
    for path in sorted(Path("data/accepted").glob("*.csv")):
        if first <= path.stem <= last and path.stem not in never_learn():
            rows = pd.read_csv(path)
            if "cancelled" not in rows:
                known = Path("data/labels") / path.name
                if not known.exists():
                    continue
                rows = rows.merge(pd.read_csv(known)[["viewer", "cancelled"]], on="viewer")
            parts.append(rows)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=NUM + CAT + ["cancelled"])


def chance(model, rows):
    return model.predict_proba(rows[list(model.feature_names_in_)])[:, 1]


def gap_low(left, live, new, times=1000):
    """The low end of a 95% bootstrap interval for (new AUC - live AUC), on the same rows."""
    draw, gaps = np.random.default_rng(0), []
    for _ in range(times):
        i = draw.integers(0, len(left), len(left))
        gaps.append(roc_auc_score(left[i], new[i]) - roc_auc_score(left[i], live[i]))
    return float(np.percentile(gaps, 2.5))


def groups(rows, month):
    """The agreed groups: every plan, city and device, and viewers who joined in the last six months."""
    plan = rows.plan.replace("Premium Annual", "Premium")
    since = (pd.Period(month) - 5).start_time
    found = {"new viewers": pd.to_datetime(rows.signup_date) >= since}
    for column, values in [("plan", plan), ("city", rows.city), ("device", rows.device)]:
        for value in sorted(values.dropna().unique()):
            found[f"{column} {value}"] = values == value
    return {name: mask.to_numpy() for name, mask in found.items()}


def house_rules(columns):
    """The columns that break a rule, each with the reason. A model that reads one is never published."""
    return [f"{column}: {NEVER[column]}" for column in sorted(set(columns)) if column in NEVER]


def reach(model, live, rows, month):
    """For each agreed group: its leavers, and the share of them that the live and the new model would offer to."""
    left, line = rows.cancelled.to_numpy(dtype=int) == 1, read_params()["threshold"]
    old, new = chance(live, rows) > line, chance(model, rows) > line
    return [(name, int((left & mask).sum()), float(old[left & mask].mean()), float(new[left & mask].mean()))
            for name, mask in groups(rows, month).items() if (left & mask).sum() >= GROUP_LEAVERS]


def judge(model, live, rows, month):
    """A list of (check, passed, words). The answer is yes only if every one passed."""
    left = rows.cancelled.to_numpy(dtype=int)
    if not MIN_LEAVERS <= left.sum() < len(left):
        return [("test rows", False, f"{len(left)} rows with {left.sum()} leavers, too few to judge")]
    if model is None:
        return [("model", False, "no model to judge")]
    broken = house_rules(NUM + CAT + list(model.feature_names_in_))
    if broken:
        return [("columns", False, f"breaks a house rule: {'; '.join(broken)}")]
    extra = sorted(set(model.feature_names_in_) - set(NUM + CAT))
    if extra:
        return [("columns", False, f"it asks for {', '.join(extra)}, not on the agreed list")]
    new, old = chance(model, rows), chance(live, rows)
    rule = roc_auc_score(left, rows.days_since_visit.fillna(0))
    auc, before = roc_auc_score(left, new), roc_auc_score(left, old)
    ratio = new.mean() / left.mean()
    low = gap_low(left, old, new)
    worse = []
    for name, mask in groups(rows, month).items():
        if left[mask].sum() >= GROUP_LEAVERS:
            drop = roc_auc_score(left[mask], old[mask]) - roc_auc_score(left[mask], new[mask])
            if drop > GROUP_DROP:
                worse.append(f"{name} down {drop:.3f}")
    table = reach(model, live, rows, month)
    short = [f"{name} {new:.0%} of leavers, live {old:.0%}" for name, _, old, new in table if new < REACH * old]
    return [
        ("test rows", True, f"{len(left)} rows, {left.sum()} leavers"),
        ("columns", True, "only agreed columns"),
        ("believable chances", HONEST[0] <= ratio <= HONEST[1], f"it says {new.mean():.3f}, {left.mean():.3f} left"),
        ("beats the simple rule", auc >= rule + BEATS_RULE, f"AUC {auc:.3f}, the rule gets {rule:.3f}"),
        ("no worse than live", low >= NO_WORSE, f"AUC {auc:.3f} against {before:.3f}, gap at worst {low:+.3f}"),
        ("groups", not worse, "; ".join(worse) or "no agreed group lost more than " + str(GROUP_DROP)),
        ("offers by group", bool(table) and not short,
         "; ".join(short) or (f"{len(table)} groups compared" if table else "no group is big enough to compare")),
    ]


def waive(results, check, who, why, trained_by):
    """A person may overrule three of the checks, never for their own model and never without a reason."""
    if check not in MAY_WAIVE:
        raise ValueError(f"nobody may overrule {check!r}")
    if not why.strip() or who == trained_by:
        raise ValueError("needs a reason, from somebody who did not train the model")
    return [(c, True, f"{w} (overruled by {who}: {why})") if c == check and not ok else (c, ok, w) for c, ok, w in results]


def usher(report="reports/usher-launch.txt"):
    """Usher's own launch check is the gate. No saved report means no."""
    path = Path(report)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    marks = [line.split()[0] for line in lines if line.startswith(("  pass", "  FAIL"))]
    return [("launch check", len(marks) == 6 and "FAIL" not in marks, f"{marks.count('pass')} of 6 gates pass")]


def without_each_column(month):
    """Train the live model again without one column at a time, and score each on the test month."""
    params = read_params()
    learn, test = months(params["train_from"], params["train_to"]), answered(month, month)
    left = test.cancelled.to_numpy(dtype=int)
    if left.sum() < MIN_LEAVERS or params["train_to"] >= month:
        print(f"cannot compare on {month}: too few answers, or the live model learnt from it")
        return 2
    full = train(learn, params["C"])
    print(f"all {len(NUM + CAT)} columns: AUC {roc_auc_score(left, chance(full, test)):.3f} on {month}")
    for column in NUM + CAT:
        blank = learn.assign(**{column: 0 if column in NUM else "-"})
        model = train(blank, params["C"])
        rows = test.assign(**{column: 0 if column in NUM else "-"})
        print(f"  without {column:17} AUC {roc_auc_score(left, chance(model, rows)):.3f}")
    return 0


def record(what, results):
    """One line for every judgement, so that "who let this out?" has an answer."""
    log = Path("reports/gate.csv")
    log.parent.mkdir(parents=True, exist_ok=True)
    first = not log.exists()
    with log.open("a", encoding="utf-8", newline="\n") as out:
        out.write("model,answer,failed,overruled\n" if first else "")
        failed = "; ".join(c for c, ok, _ in results if not ok)
        overruled = "; ".join(w for _, ok, w in results if ok and "(overruled by" in w)
        out.write(f'{what},{"NO" if failed else "YES"},"{failed}","{overruled.replace(chr(34), chr(39))}"\n')


def show(results):
    for check, ok, words in results:
        print(f"  {'pass' if ok else 'FAIL'}  {check:22} {words}")
    yes = all(ok for _, ok, _ in results)
    print("YES, it may go out" if yes else "NO")
    return 0 if yes else 1


def main(args):
    if args == ["rules"]:
        broken = house_rules(NUM + CAT)
        print("\n".join(broken) or f"{len(NUM + CAT)} columns, no house rule broken")
        return 1 if broken else 0
    if args[:1] == ["usher"]:
        results = usher()
        record("usher", results)
        return show(results)
    if args[:1] == ["columns"] and len(args) == 2:
        return without_each_column(args[1])
    if args[:1] == ["churn"] and (len(args) == 4 or len(args) == 8 and args[4] == "waive"):
        first, last, month = args[1:4]
        if not first <= last < month:             # never judge a model on a month it learnt from
            print(f"the test month must come after the training months: {first} to {last}, then {month}?")
            return 2
        for one in pd.period_range(first, last, freq="M").astype(str):      # a missing month must not pass in silence
            if not Path(f"data/accepted/{one}.csv").exists() or (one >= "2027" and not Path(f"data/labels/{one}.csv").exists()):
                print(f"no file or no answers for {one}: nothing judged")
                return 2
        params = read_params()
        if (first, last) == (params["train_from"], params["train_to"]):
            print("params.yaml already names these months: that would compare the model with itself")
            return 2
        live = train(months(params["train_from"], params["train_to"]), params["C"])
        learnt = answered(first, last)
        model = train(learnt, params["C"]) if learnt.cancelled.nunique() == 2 else None
        results = judge(model, live, answered(month, month), month)
        if len(args) == 8:
            try:
                results = waive(results, args[5], args[6], args[7], TRAINED_BY)
            except ValueError as refused:
                print(f"refused: {refused}")        # and the answer stays as it was
        record(f"churn {first} to {last} on {month}", results)
        print(f"churn model of {first} to {last}, judged on {month}")
        return show(results)
    print("say what to judge: churn FIRST LAST TEST, columns MONTH, rules, or usher")
    return 2                  # nothing judged is not a yes


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
