"""Four watchers: the service, the data going in, the answers coming out, and what really happened.

    python -m src.booth.watch night 2027-07 2027-07-31    the month being served, and today's date
    python -m src.booth.watch alive                       has the watcher itself run in the last 26 hours?

Every alarm says how loud it is (page, ticket or log) and what to do. Exit code: 0 nothing to do,
1 something to do, 2 a watcher could not look.
"""
import csv
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score

from src.booth import features, router
from src.booth.checks import check, last_accepted
from src.booth.registry import live, record

SERVED = Path("reports/served")      # one file a month, one line a request. Viewer ids: keep it private
PREDICTED = Path("reports/predictions")
BEAT = Path("reports/watch.beat")
REFUSED, FALLBACK = 0.02, 0.05       # shares of requests that are worth a ticket
SLOW_MS = 200                        # the service's own time limit
AUC_FLOOR = 0.80                     # calm months scored 0.85 to 0.88
GAP, LEAVERS = 0.10, 15              # a group: said and left this far apart, with this many leavers


def memory_mb():
    """The most memory this process has held, in MB."""
    if sys.platform != "win32":
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024))
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(f"s{i}", ctypes.c_size_t) for i in range(8)]

    counters = Counters(cb=ctypes.sizeof(Counters))
    kernel, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return round(counters.s0 / 1024 ** 2)            # s0 is the peak working set


def note(**line):
    """Called by the service. A log that cannot be written must never break an answer."""
    month = os.environ.get("BOOTH_MONTH") or time.strftime("%Y-%m")       # the variable is for drills
    try:
        SERVED.mkdir(parents=True, exist_ok=True)
        with (SERVED / f"{month}.jsonl").open("a", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps(line) + "\n")
    except OSError as error:
        print(f"watch: cannot write the request log: {error}", file=sys.stderr)


def served(month):
    """The logged requests of a month. A line cut in half by a crash is counted, not trusted."""
    path = SERVED / f"{month}.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            rows.append({"status": "damaged"})
    return rows


def predictions(month):
    """What was said about each viewer that month: the night table, then any live answer on top of it."""
    found = {}
    path = PREDICTED / f"{month}.csv"
    if path.exists():
        for row in pd.read_csv(path).itertuples():
            offered = row.chance > record("churn", int(row.version))["settings"]["threshold"]
            found[row.viewer] = (row.chance, bool(offered), int(row.version), "night table")
    for line in served(month):
        if line.get("viewer") and "offer" in line:
            found[line["viewer"]] = (line["chance"], line["offer"], line["version"], line["source"])
    rows = [(v, *said) for v, said in found.items()]
    return pd.DataFrame(rows, columns=["viewer", "chance", "offer", "version", "source"])


def service(month, today):
    rows = served(month)
    if not rows:
        return [("ticket", "no requests are logged for this month, so the service cannot be seen",
                 "ask GET /ready, then see that reports/served can be written")]
    said = [r for r in rows if "source" in r]
    refused = [r for r in rows if "status" in r]
    alarms = [("log", f"{len(said)} answers, {len(refused)} requests refused or damaged", "nothing")]
    if len(refused) > REFUSED * len(rows):
        wrong = sorted({name for r in refused for name in r.get("wrong", [])})
        alarms.append(("ticket", f"{len(refused) / len(rows):.0%} of requests are refused ({', '.join(wrong) or 'size'})",
                       "find which caller changed, and tell them the column"))
    other = [r for r in said if r["source"] != "model"]
    if len(other) > FALLBACK * len(said):
        alarms.append(("ticket", f"{len(other) / len(said):.0%} of answers did not come from the model",
                       "read GET /ready and the switch"))
    for version in sorted({r["version"] for r in said if r["version"]}):
        mine = [r for r in said if r["version"] == version]
        p99, mb = pd.Series([r["ms"] for r in mine]).quantile(0.99), max(r["mb"] for r in mine)
        level = "ticket" if p99 > SLOW_MS else "log"
        alarms.append((level, f"version {version}: 99 in 100 answers within {p99:.0f} ms, at most {mb} MB",
                       "compare with last month" if level == "log" else "look for a slower model or a busy machine"))
    return alarms


def data(month, today):
    path = Path("data/accepted") / f"{month}.csv"
    if not path.exists():
        return [("ticket", f"there is no accepted file for {month}", "find out why it did not arrive")]
    answer, reasons, _ = check(pd.read_csv(path), last_accepted(month), month)
    level = {"stop": "page", "set aside": "ticket", "warn": "ticket", "accept": "log"}[answer]
    alarms = [(level, f"the month's file: {answer}" + (f" ({'; '.join(reasons)})" if reasons else ""),
               "hold the offers and ask the app team for the export" if answer == "stop" else "read it")]
    blank = [r["blank"] for r in served(month) if "blank" in r]
    for name in sorted({n for row in blank for n in row}):
        share = sum(name in row for row in blank) / len(blank)
        if share > 0.2:
            alarms.append(("ticket", f"{name} is blank in {share:.0%} of live requests", "ask the caller"))
    return alarms


def answers(month, today):
    said = predictions(month)
    alarms = []
    if said.empty:
        return [("ticket", "nothing was answered this month", "see that the night job and the service run")]
    scored = said[said.source.isin(["model", "night table"])]     # the rule gives no score, by design
    odd = int((~scored.chance.between(0, 1)).sum())              # a blank is not between 0 and 1 either
    if odd:
        alarms.append(("page", f"{odd} answers have a blank or impossible score", "move the switch to none"))
    share = said.offer.mean()
    alarms.append(("page" if share > router.LIMIT else "log", f"{share:.0%} of {len(said)} viewers get an offer",
                   "stop the release or hold the offers" if share > router.LIMIT else "nothing"))
    now = router.state()
    if now["challenger"] is not None and router.mode() == "model":     # judge the service's own answers
        mine = said[said.source == "model"]
        mine = mine.assign(by=mine.version.astype(int).astype(str))
        verdict, words = router.judge(mine, now)
        if verdict == "stop":
            sample = last_accepted("9999").head(200)
            alarms.append(("page", f"{words}; {router.stop('watch', words, sample)}", "read reports/router.csv"))
    table = features.OUT / "latest.csv"
    if table.exists():
        rows = pd.read_csv(table, parse_dates=["computed_at"])
        wrong = len(features.compare(rows, features.read_events()))
        alarms.append(("ticket" if wrong else "log", f"{len(rows)} served values, {wrong} cannot be repeated",
                       "run features compare and find the second definition" if wrong else "nothing"))
    else:
        alarms.append(("ticket", "no table of served values, so nothing was compared", "run features latest"))
    return alarms


def outcomes(month, today):
    """Late answers, joined by the month that was predicted."""
    earlier = sorted({p.stem for folder, end in ((PREDICTED, "csv"), (SERVED, "jsonl"))
                      for p in folder.glob(f"*.{end}") if p.stem < month})
    for when in reversed(earlier):
        path = Path("data/labels") / f"{when}.csv"
        if not path.exists():
            continue
        known = pd.read_csv(path)
        said = predictions(when)
        joined = said.merge(known[known.known_on <= today], on="viewer")
        if len(joined):
            break
    else:
        return [("log", "no answers have arrived for any predicted month: quality is unknown", "ask when they are due")]
    alarms = [("log" if len(joined) == len(said) else "ticket",
               f"{when}: answers for {len(joined)} of {len(said)} predictions",
               "nothing" if len(joined) == len(said) else "chase the rest; the score is partial")]
    scored = joined.dropna(subset="chance")
    if scored.cancelled.nunique() < 2:
        return alarms + [("log", f"{when}: too few answers to score", "wait")]
    auc, said_share, left = roc_auc_score(scored.cancelled, scored.chance), scored.chance.mean(), scored.cancelled.mean()
    alarms.append(("ticket" if auc < AUC_FLOOR else "log", f"{when}: AUC {auc:.2f}, said {said_share:.0%} would leave, {left:.0%} left",
                   "look for what changed, then retrain or hold" if auc < AUC_FLOOR else "nothing"))
    people = scored.merge(pd.read_csv(f"data/accepted/{when}.csv", usecols=["viewer", "city"]), on="viewer")
    for city, group in people.groupby("city"):
        gap = group.cancelled.mean() - group.chance.mean()
        if group.cancelled.sum() >= LEAVERS and abs(gap) >= GAP:
            alarms.append(("ticket", f"{when} {city}: said {group.chance.mean():.0%}, {group.cancelled.mean():.0%} left"
                                     f" ({len(group)} viewers)", "ask the product team what changed there"))
    return alarms


WATCHERS = [service, data, answers, outcomes]


def night(month, today):
    """Run every watcher. One that breaks says so, and the others still look."""
    found, broken = [], False
    for watcher in WATCHERS:
        try:
            alarms = watcher(month, today)
        except Exception as error:
            broken = True
            alarms = [("ticket", f"the watcher itself failed: {type(error).__name__}: {error}", "fix the watcher")]
        found += [(level, watcher.__name__, says, do) for level, says, do in alarms]
    BEAT.parent.mkdir(parents=True, exist_ok=True)
    path = Path("reports/watch.csv")
    first = not path.exists()
    with path.open("a", encoding="utf-8", newline="\n") as out:
        rows = csv.writer(out, lineterminator="\n")
        if first:
            rows.writerow(["month", "level", "watcher", "says", "do"])
        rows.writerows([month, *alarm] for alarm in found)
    BEAT.write_text(str(time.time()), encoding="utf-8")
    loud = any(level != "log" for level, *_ in found)
    return found, 2 if broken else int(loud)


def alive(now=None):
    """The watcher's own heartbeat. Run this from somewhere else than the watcher."""
    try:
        age = (now or time.time()) - float(BEAT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return age < 26 * 3600


if __name__ == "__main__":
    command, *args = sys.argv[1:] or ["help"]
    if command == "night" and len(args) == 2:
        if live("churn") is None:
            sys.exit("refused: no churn version is live")
        found, code = night(*args)
        for level, watcher, says, do in found:
            print(f"{level:6} {watcher:8} {says}")
            if level != "log":
                print(f"{'':16}do: {do}")
        sys.exit(code)
    elif command == "alive":
        ok = alive()
        print("the watcher ran in the last 26 hours" if ok else "NO RUN in the last 26 hours: look at the schedule")
        sys.exit(0 if ok else 1)
    else:
        sys.exit(__doc__)
