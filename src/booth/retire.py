"""Are the hosted models on our list still there? Reads a dated table that a person keeps. No network.

    python -m src.booth.retire                        as of today
    python -m src.booth.retire --today 2027-01-01

Exit 0: nothing to do. 1: a model is gone, or goes within 30 days. 2: the table is too old or unreadable to judge.
"""
import csv
import datetime as dt
import sys

TABLE = "prompts/providers.csv"
ACT, SOON, FRESH = 30, 90, 45            # days


def judge(row, today):
    date, kind = row["retires"].strip(), row["kind"].strip()
    if kind == "none":
        return "ok", "no date announced"
    left = (dt.date.fromisoformat(date) - today).days
    if kind == "not-before":                                  # a promise, not an ending
        if left > 0:
            return "ok", f"not before {date}"
        return "watch", f"the promise ran out on {date}: a date may be announced"
    if kind != "date":
        raise ValueError(f"unknown kind {kind!r}")
    if left <= 0:
        return "GONE", f"retired on {date}"
    words = f"{left} days left ({date})"
    return ("ACT" if left <= ACT else "soon" if left <= SOON else "ok"), words


def check(rows, today):
    """The lines to print, and the exit code."""
    if not rows:
        raise ValueError("the table is empty")
    lines, codes = [], set()
    for row in rows:
        word, why = judge(row, today)
        old = (today - dt.date.fromisoformat(row["read"])).days
        if old > FRESH:
            why += f"; nobody has re-read the page for {old} days"
            codes.add(2)
        if word in ("GONE", "ACT"):
            codes.add(1)
        lines.append(f"{word:<6} {row['model']:<27} {why}")
    return lines, 1 if 1 in codes else 2 if 2 in codes else 0


def main(args):
    try:
        today = dt.date.fromisoformat(args[1]) if args[:1] == ["--today"] else dt.date.today()
        with open(TABLE, encoding="utf-8", newline="") as file:
            lines, code = check(list(csv.DictReader(file)), today)
    except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError) as error:
        print(f"NOT JUDGED: {error}")
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
