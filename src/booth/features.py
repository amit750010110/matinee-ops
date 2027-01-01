"""One definition of every value a model reads, used to train and to score.

python -m src.booth.features latest "2027-04-30 02:00"    write the table that scoring reads
python -m src.booth.features compare                      work the served values out again
"""
import sys
from pathlib import Path

import pandas as pd

# the ten columns the churn model reads today
NUM = ["fee", "profiles", "age", "hours_watched", "days_since_visit", "support_tickets", "payment_failures"]
CAT = ["plan", "city", "device"]

WINDOW = pd.Timedelta(days=30)
MAX_AGE = pd.Timedelta(hours=48)       # older than this and scoring will not use it
OUT = Path("data/work/features")


def model_columns(rows):
    """What the churn model is given, in training and in scoring."""
    return rows[NUM + CAT]


def read_events(path="data/events.csv"):
    return pd.read_csv(path, parse_dates=["watched_at", "arrived_at"])


def hours_30d(events, asks):
    """asks: columns viewer and asked_at. For each row, the hours watched in the 30 days before asked_at,
    counting only what had arrived by then. Blank means we had never seen this viewer."""
    rows = asks[["viewer", "asked_at"]].reset_index(drop=True)
    joined = rows.assign(ask=rows.index).merge(events, on="viewer")
    known = joined[(joined.watched_at < joined.asked_at) & (joined.arrived_at <= joined.asked_at)]
    inside = known[known.watched_at >= known.asked_at - WINDOW]
    minutes = inside.groupby("ask").minutes.sum().reindex(known.ask.unique(), fill_value=0)
    return pd.Series(minutes.reindex(rows.index).to_numpy() / 60, index=asks.index, name="hours_30d")


def training_table(events, asks):
    """For learning: every question with the value as it was when it was asked."""
    return asks.assign(hours_30d=hours_30d(events, asks))


def latest(events, viewers, now):
    """For scoring: one row per viewer, as of now."""
    now = pd.Timestamp(now)
    asks = pd.DataFrame({"viewer": list(viewers), "asked_at": now})
    return pd.DataFrame({"viewer": asks.viewer, "computed_at": now, "hours_30d": hours_30d(events, asks)})


def read(table, viewer, now):
    """One value for scoring, or None and the reason."""
    found = table[table.viewer == viewer]
    if found.empty or pd.isna(found.hours_30d.iloc[0]):
        return None, "never computed"
    if pd.Timestamp(now) - found.computed_at.iloc[0] > MAX_AGE:
        return None, "too old"
    return float(found.hours_30d.iloc[0]), "ok"


def compare(served, events):
    """served: viewer, computed_at, hours_30d, as they were used. Returns the rows we cannot repeat."""
    again = hours_30d(events, served.rename(columns={"computed_at": "asked_at"}))
    same = (served.hours_30d - again).abs().lt(0.005) | (served.hours_30d.isna() & again.isna())
    return served[~same].assign(worked_out_now=again[~same].round(2))


if __name__ == "__main__":
    command, *args = sys.argv[1:] or ["help"]
    events = read_events()
    if command == "latest" and len(args) == 1:
        OUT.mkdir(parents=True, exist_ok=True)
        table = latest(events, sorted(events.viewer.unique()), args[0])
        table.to_csv(OUT / "latest.csv", index=False, lineterminator="\n", float_format="%.4f")
        print(f"{len(table)} viewers, as of {args[0]}")
    elif command == "compare":
        path = OUT / "latest.csv"
        if not path.exists():
            sys.exit(f"nothing to compare: {path.as_posix()} is not there")
        served = pd.read_csv(path, parse_dates=["computed_at"])
        wrong = compare(served, events)
        print(f"{len(served)} served values, {len(wrong)} that we cannot repeat")
        if len(wrong):
            print(wrong.head().to_string(index=False))
            sys.exit(1)
    else:
        sys.exit(__doc__)
