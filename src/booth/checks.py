"""Is this month's file fit to use? Every file that lands is asked the same questions.

Run it from the project folder:  python -m src.booth.checks data/incoming/2027-01.csv
Four answers: accept, warn (use it and tell a person), set aside (use it without the bad rows), stop.
"""
import calendar
import sys
from pathlib import Path

import pandas as pd

COLUMNS = ["viewer", "household", "plan", "fee", "profiles", "age", "city", "device", "signup_date",
           "hours_watched", "days_since_visit", "support_tickets", "payment_failures", "promo_code"]
PLANS = ["Mobile", "Basic", "Premium", "Premium Annual"]
RANGES = {"fee": (99, 10_000), "age": (0, 120), "days_since_visit": (0, 366),     # age 0 means "not given"
          "support_tickets": (0, 50), "payment_failures": (0, 50)}
TYPICAL = ["hours_watched", "days_since_visit"]    # compare their middle value with last month's
FEW = 0.01          # more bad rows than this and the whole file stops
BAND = 0.25         # a middle value this far from last month's earns a warning
BROKEN = 3          # three times larger or smaller stops the file


def bad_rows(rows, month):
    """One True/False column per rule; True marks a row that breaks it. A blank never breaks a range."""
    year, number = map(int, month.split("-"))
    ranges = {**RANGES, "hours_watched": (0, calendar.monthrange(year, number)[1] * 24)}
    broken = {}
    for column, (low, high) in ranges.items():
        values = pd.to_numeric(rows[column], errors="coerce")
        words = values.isna() & rows[column].notna()          # something is written there, and it is no number
        broken[column] = words | (values < low) | (values > high)
    return pd.DataFrame(broken)


def check(rows, last, month):
    """Return (answer, reasons, rows to use). `last` is the most recent accepted file."""
    missing = [c for c in COLUMNS if c not in rows]
    if missing:
        return "stop", [f"missing column: {', '.join(missing)}"], rows.iloc[:0]
    if len(rows) == 0:
        return "stop", ["no rows"], rows
    stop, warn = [], []
    repeated = int(rows.viewer.duplicated().sum())
    if repeated:
        stop.append(f"{repeated} viewers appear twice")
    if not 0.8 <= len(rows) / len(last) <= 1.2:
        stop.append(f"{len(rows)} rows, last month had {len(last)}")
    for column in TYPICAL:
        now, then = pd.to_numeric(rows[column], errors="coerce").median(), last[column].median()
        if pd.isna(now):                                      # every value blank: a ceiling says nothing
            stop.append(f"no numbers in {column}")
        elif then > 0 and not 1 / BROKEN <= now / then <= BROKEN:
            stop.append(f"middle {column} went from {then:g} to {now:g}")
        elif then > 0 and abs(now / then - 1) > BAND:
            warn.append(f"middle {column} went from {then:g} to {now:g}")
    broken = bad_rows(rows, month)
    bad = broken.any(axis=1)
    for column, count in broken.sum().items():
        if count:
            (stop if bad.mean() > FEW else warn).append(f"impossible {column}: {count} of {len(rows)} rows")
    unknown = sorted(set(rows.plan.dropna()) - set(PLANS))
    if unknown:
        warn.append(f"new plan: {', '.join(unknown)}")
    extra = [c for c in rows if c not in COLUMNS + ["cancel_reason", "cancelled"]]
    if extra:
        warn.append(f"new column: {', '.join(extra)}")
    if stop:
        return "stop", stop + warn, rows.iloc[:0]
    if bad.any():
        return "set aside", warn, rows[~bad]
    return ("warn" if warn else "accept"), warn, rows


def last_accepted(month, folder="data/accepted"):
    earlier = sorted(p for p in Path(folder).glob("*.csv") if p.stem[:7] < month)
    return pd.read_csv(earlier[-1])


def take(path):
    """Check one landed file and put it, or what is wrong with it, where it belongs."""
    path = Path(path)
    month = path.stem[:7]
    try:
        rows = pd.read_csv(path)
    except pd.errors.EmptyDataError:                          # 0 bytes: not even a header line
        rows = pd.DataFrame()
    answer, reasons, good = check(rows, last_accepted(month), month)
    if not len(rows.columns):
        reasons = ["the file is empty: no header and no rows"]
    accepted, held = Path("data/accepted"), Path("data/quarantine")
    home = accepted / f"{month}.csv"
    same = home.exists() and pd.read_csv(home).equals(good.reset_index(drop=True))
    if answer != "stop" and home.exists() and not same:      # never swap an accepted month without a person
        answer, good = "stop", rows.iloc[:0]
        reasons = [f"{month} is already accepted, with other rows"] + reasons
    accepted.mkdir(parents=True, exist_ok=True)
    held.mkdir(parents=True, exist_ok=True)
    if answer == "stop":
        (held / path.name).write_bytes(path.read_bytes())       # kept exactly as it arrived
    else:
        if not same:                                            # the same file again changes nothing
            good.to_csv(home, index=False, lineterminator="\n")
        if len(good) < len(rows):
            rows.drop(good.index).to_csv(held / path.name, index=False, lineterminator="\n")
    if answer == "stop" or len(good) < len(rows):
        (held / f"{path.name}.why.txt").write_text("\n".join(reasons) + "\n", encoding="utf-8")
    report = Path("reports/checks.csv")                       # one line for every file that ever landed
    report.parent.mkdir(parents=True, exist_ok=True)
    first = not report.exists()
    with report.open("a", encoding="utf-8", newline="\n") as log:
        log.write("file,answer,rows_in,rows_used,reasons\n" if first else "")
        log.write(f'{path.name},{answer},{len(rows)},{len(good)},"{"; ".join(reasons)}"\n')
    return answer, reasons


if __name__ == "__main__":
    if len(sys.argv) < 2:                  # no file is not good news
        sys.exit("name at least one file to check")
    stopped = 0
    for name in sys.argv[1:]:
        answer, reasons = take(name)
        stopped += answer == "stop"
        print(f"{answer:9}  {Path(name).name}")
        for reason in reasons:
            print(f"           {reason}")
    sys.exit(1 if stopped else 0)          # a stopped file must stop whatever runs next
