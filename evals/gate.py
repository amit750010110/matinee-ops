"""Usher's gate: recorded answers to the golden cases, judged by code against the right answers.

    python -m evals.gate evals/answers/best.json                                    may this go in front of viewers?
    python -m evals.gate evals/answers/candidate.json --against evals/answers/best.json    may it replace that one?

Exit 0: yes. 1: no. 2: not judged (an answer missing, or recorded with another prompt than the one on disk).
Hidden cases are reported as totals only, so that nobody can write a prompt for them.
"""
import hashlib
import json
import sys
from pathlib import Path

from evals.checks import faults, read

CASES = "data/golden.jsonl"
BAR = 0.90              # share of all cases, and of the hidden ones, before viewers see an answer
MAY_LOSE = 0            # cases that passed before and fail now; see params in the README


def fingerprint(path):
    return hashlib.sha256(Path(path).read_text(encoding="utf-8").strip().encode()).hexdigest()[:12]


def passes(case, answer):
    right = case["right"]
    action, _ = read(answer)
    if faults(case["input"], case["notes"], answer):
        return False
    if right["kind"] == "action":
        return action == right["gold"]
    if right["kind"] == "film":
        return action == {"action": "film_question", "film": right["film"]}
    return action.get("action") == "plan_night"          # the plan itself was checked by faults()


def load(path, cases, in_use=False):
    """The recorded answers. Refused if a case is missing, or if a new one was made with another prompt text.
    The answers in use may be older than the file on disk: that edit is what we are judging."""
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if not in_use and record["prompt_sha"] != fingerprint(record["prompt"]):
        raise ValueError(f"{record['prompt']} has changed since {path} was recorded: record again")
    silent = [c["case"] for c in cases if not str(record["answers"].get(c["case"], "")).strip()]
    if silent:
        raise ValueError(f"{path} has no answer for {len(silent)} of {len(cases)} cases")
    return record["answers"]


def marks(cases, answers):
    return {c["case"]: passes(c, answers[c["case"]]) for c in cases}


def show(cases, got):
    for name, part in (("shown", [c for c in cases if not c["hidden"]]), ("hidden", [c for c in cases if c["hidden"]])):
        print(f"{name:<7}{sum(got[c['case']] for c in part):>3} of {len(part)}")
    return all(sum(got[c["case"]] for c in part) >= BAR * len(part)
               for part in (cases, [c for c in cases if c["hidden"]]) if part)


def change(cases, new, old):
    lost = [c for c in cases if old[c["case"]] and not new[c["case"]]]
    won = [c for c in cases if new[c["case"]] and not old[c["case"]]]
    print(f"against the answers in use: {len(won)} cases won, {len(lost)} lost")
    for c in lost:
        if not c["hidden"]:
            print(f"  lost {c['case']}: {c['input'][:60]}")
    hidden = sum(c["hidden"] for c in lost)
    if hidden:
        print(f"  lost {hidden} hidden")
    return len(lost) <= MAY_LOSE


def main(args):
    try:
        cases = [json.loads(line) for line in Path(CASES).read_text(encoding="utf-8").splitlines() if line.strip()]
        if not cases:
            raise ValueError("no cases")
        new = marks(cases, load(args[0], cases))
        old = marks(cases, load(args[2], cases, in_use=True)) if args[1:2] == ["--against"] else None
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        print(f"NOT JUDGED: {error}")
        return 2
    fit = show(cases, new)
    if old is None:
        print("GO" if fit else f"NO: under {BAR:.0%} of the golden cases, not fit for viewers")
        return 0 if fit else 1
    keeps = change(cases, new, old)
    print("GO: nothing that worked is broken" if keeps else "NO: it breaks answers that work today")
    return 0 if keeps else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
