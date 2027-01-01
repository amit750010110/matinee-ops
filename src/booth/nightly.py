"""One round of the Booth's watching, made to be started by a schedule and not by a person.

    python -m src.booth.nightly        one round now, by hand

A round judges what has landed in data/inbox/, runs the four watchers, asks retrain.py whether to train, and adds one
line to reports/watch-log.csv. If a person is wanted it says why in reports/ALARM.txt: read it, act, delete it.
It never moves a model to live. BOOTH_TODAY=2027-04-30 makes a round read that day of the course's made-up year.
"""
import csv
import os
from datetime import date, datetime
from pathlib import Path

from src.booth import checks, retrain, watch

INBOX = Path("data/inbox")                  # put a new month's file here. It is judged once, then moved
LOG = Path("reports/watch-log.csv")
ALARM = Path("reports/ALARM.txt")


def receive():
    """Judge every file that has landed, keep it as it arrived in data/incoming/, and say which ones need a person."""
    wanted = []
    for path in sorted(INBOX.glob("*.csv")):
        try:
            answer, reasons = checks.take(path)
        except Exception as error:          # a file we cannot judge is not a good file
            answer, reasons = "stop", [f"could not be judged: {type(error).__name__}"]
        if answer != "accept":
            wanted.append(f"file {path.name}: {answer}: {'; '.join(reasons)}")
        home, number = Path("data/incoming") / path.name, 2
        while home.exists():
            home, number = home.with_name(f"{path.stem}.{number}.csv"), number + 1
        home.parent.mkdir(parents=True, exist_ok=True)
        path.replace(home)
    return wanted


def one_round(trigger="person"):
    """Do the whole round. Returns what is new in ALARM.txt."""
    day = os.environ.get("BOOTH_TODAY") or date.today().isoformat()
    at = datetime.now().isoformat(timespec="seconds")
    files = receive()
    found, watched = watch.night(day[:7], day)
    wanted = files + [f"{level} {watcher}: {says} -> {do}" for level, watcher, says, do in found if level != "log"]
    decided = retrain.main(["run", day, "nightly", "scheduled round" if trigger == "schedule" else "by hand"])
    if decided in (1, 3):
        wanted.append(f"retrain needs a person (exit {decided}): see reports/retrain.csv")
    known = ALARM.read_text(encoding="utf-8") if ALARM.exists() else ""
    new = [line for line in wanted if f" | {line}\n" not in known]        # say a thing once, not every round
    if new:
        ALARM.parent.mkdir(parents=True, exist_ok=True)
        with ALARM.open("a", encoding="utf-8", newline="\n") as out:
            out.writelines(f"{at} | {line}\n" for line in new)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    first = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="\n") as out:
        rows = csv.writer(out, lineterminator="\n")
        if first:
            rows.writerow(["at", "day", "started_by", "watch_exit", "retrain_exit", "new_alarms"])
        rows.writerow([at, day, trigger, watched, decided, len(new)])
    print(f"round for {day}, started by {trigger}: watch {watched}, retrain {decided}, {len(new)} new alarm lines")
    for line in new:
        print(f"  ALARM {line}")
    return new


if __name__ == "__main__":
    one_round()
