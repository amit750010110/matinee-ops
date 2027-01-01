"""Look at a sample of live answers, and set the failing ones out for a person to turn into golden cases.

    python -m evals.live data/traces.jsonl            the first 5 answers of every day, checked by code

Writes evals/candidates.jsonl. A person reads it, writes the right answer beside each line that deserves it, and
moves that line into the golden cases. Messages can hold names and card numbers: mask before you copy (Topic 16.4).
"""
import json
import sys
from collections import Counter
from pathlib import Path

from evals.checks import faults

PER_DAY = 5           # a busy service would count by the hour: ours has a handful of requests in an hour


def sample(traces, per_day=PER_DAY):
    """The first few of each day, so that a busy day cannot crowd out a quiet one."""
    taken, chosen = Counter(), []
    for trace in traces:
        day = trace["when"][:10]
        if taken[day] < per_day:
            taken[day] += 1
            chosen.append(trace)
    return chosen


def failures(traces):
    out = []
    for t in traces:
        notes = next((s.get("output") for s in t["spans"] if s["name"] == "search"), None)
        found = faults(t["input"], notes, t["reply"])
        if found or t["spans"][0]["status"] != "ok":
            out.append({"trace": t["trace"], "when": t["when"], "faults": found or ["stopped"]})
    return out


def main(args):
    try:
        traces = [json.loads(line) for line in Path(args[0]).read_text(encoding="utf-8").splitlines() if line.strip()]
        if not traces:
            raise ValueError("no traces: that is a broken feed, not a good day")
        chosen = sample(traces)
        bad = failures(chosen)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        print(f"NOT JUDGED: {error}")
        return 2
    Path("evals/candidates.jsonl").write_text("".join(json.dumps(b) + "\n" for b in bad), encoding="utf-8", newline="\n")
    print(f"{len(traces)} traces, {len(chosen)} looked at, {len(bad)} set out in evals/candidates.jsonl")
    for name, count in Counter(f for b in bad for f in b["faults"]).most_common():
        print(f"  {count:>3}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
