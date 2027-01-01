"""An audit trail that shows when a line was changed: each line carries a mark of the one before.

    python -m src.booth.trail                  check every line
    python -m src.booth.trail <mark>           ... and that a mark you kept elsewhere is still in it
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

LOG = Path("reports/trail.jsonl")


def mark(previous, entry):
    return hashlib.sha256((previous + json.dumps(entry, sort_keys=True)).encode()).hexdigest()[:16]


def read(log=None):
    log = log or LOG
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").split("\n") if line.strip()]


def add(who, what, why, evidence="", log=None, when=None):
    """One line: who, what, when, why, and on which evidence. Returns its mark, the new end of the chain."""
    if not who.strip() or not what.strip() or not why.strip():
        raise ValueError("a line needs who, what and why")
    log = log or LOG
    rows = read(log)
    entry = {"when": when or f"{datetime.now():%Y-%m-%d %H:%M}", "who": who, "what": what, "why": why,
             "evidence": evidence}
    entry["mark"] = mark(rows[-1]["mark"] if rows else "", entry)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(entry) + "\n")
    return entry["mark"]


def verify(kept=None, log=None):
    """(True, words) if every mark fits. `kept` is a mark someone stored outside this file."""
    previous, marks = "", []
    for number, row in enumerate(read(log), 1):
        row = dict(row)
        found = row.pop("mark", None)
        if found != mark(previous, row):
            return False, f"line {number} does not fit: it, or a line before it, was changed or removed"
        previous = found
        marks.append(found)
    if kept and kept not in marks:
        return False, f"the mark you kept ({kept}) is not here: the trail was rewritten or cut short"
    return True, f"{len(marks)} lines fit, the last mark is {previous or 'none'}"


if __name__ == "__main__":
    ok, words = verify(sys.argv[1] if len(sys.argv) > 1 else None)
    print(words)
    sys.exit(0 if ok else 1)
