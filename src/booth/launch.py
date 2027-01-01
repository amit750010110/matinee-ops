"""The launch check: every test of the Readiness Score with its proof run or opened, then a verdict for each model.

    python -m src.booth.launch                as on today
    python -m src.booth.launch 2027-04-30     as on that day

shown: the proof ran and passed, or the page is there.  promised: half the point waits for something that has never
happened, so it is not counted.  MISSING: the proof failed, no points. It changes nothing and tunes nothing.
Exit code: 0 all three models fit, 1 somebody is not, 2 a proof is missing.
"""
import contextlib
import csv
import io
import os
import sys
from datetime import date
from pathlib import Path

import pytest

from src.booth import gate, registry, retrain, watch

CLAIMS = Path("reports/readiness.csv")          # what reports/readiness.md claims: test, points, proof
GITHUB = Path("reports/github-run.txt")         # the address of a green run of checks.yml. No file: it never ran
ROUNDS = Path("reports/watch-log.csv")
NEEDS_GITHUB = {"d4", "d7", "m1", "m5", "m6", "m7", "i1", "i2", "i3", "i4"}
NEEDS_SCHEDULE = {"o2", "o3", "o4", "o5", "o6", "o7"}
AREAS = {"d": "Data", "m": "Model", "i": "Infrastructure", "o": "Monitoring"}
PAGE = "reports/readiness.md#"
PROOF = {
    "d1": ["tests/test_checks.py"], "d2": [PAGE + "## Without each column"],
    "d3": [PAGE + "## What each column costs"], "d4": ["tests/test_audit.py"], "d5": ["tests/test_forget.py"],
    "d6": ["tests/test_features.py"], "d7": ["tests/test_features.py"],
    "m1": ["README.md### Before the first merge", ".github/workflows/checks.yml#pytest"],
    "m2": [PAGE + "## An A/B test, written up"], "m3": [PAGE + "## The search"], "m4": ["tests/test_retrain.py"],
    "m5": ["tests/test_gate.py"], "m6": ["tests/test_gate.py"], "m7": ["tests/test_gate.py"],
    "i1": ["tests/test_small_run.py"], "i2": ["tests/test_checks.py", "tests/test_registry.py"],
    "i3": ["tests/test_small_run.py"], "i4": ["tests/test_ci.py"], "i5": ["tests/test_registry.py"],
    "i6": ["tests/test_router.py"], "i7": ["tests/test_router.py"],
    "o1": ["tests/test_prompts.py"], "o2": ["tests/test_watch.py"], "o3": ["tests/test_watch.py"],
    "o4": ["tests/test_retrain.py"], "o5": ["tests/test_watch.py"], "o6": ["tests/test_watch.py"],
    "o7": ["tests/test_watch.py"],
}


class Results:
    """Which test files had a pass, and which had a failure."""
    def __init__(self):
        self.passed, self.failed = set(), set()

    def pytest_runtest_logreport(self, report):
        name = report.nodeid.split("::")[0]
        if report.failed:
            self.failed.add(name)
        elif report.when == "call" and report.passed:
            self.passed.add(name)

    def pytest_collectreport(self, report):
        if report.failed:
            self.failed.add(report.nodeid.split("::")[0])


def run_tests(files):
    """The test files that ran something and failed nothing."""
    there = sorted(f for f in files if Path(f).exists())
    if not there:
        return set()
    found = Results()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        pytest.main(["-q", "-p", "no:cacheprovider", *there], plugins=[found])
    return found.passed - found.failed


def opens(item, good_tests):
    if item.startswith("tests/"):
        return item in good_tests
    path, _, words = item.partition("#")
    return Path(path).exists() and words in Path(path).read_text(encoding="utf-8")


def scheduled_rounds():
    if not ROUNDS.exists():
        return 0
    with ROUNDS.open(encoding="utf-8", newline="") as file:
        return sum(row["started_by"] == "schedule" for row in csv.DictReader(file))


def judge(claims, good_tests, github, rounds):
    """One (test, claimed, counted, word, proof) for each claim."""
    found = []
    for row in claims:
        test, claimed = row["test"], float(row["points"])
        proof = list(PROOF.get(test, []))
        if not proof or not all(opens(item, good_tests) for item in proof):
            found.append((test, claimed, 0.0, "MISSING", row["proof"]))
            continue
        waits = claimed == 1 and (test in NEEDS_GITHUB and not github or test in NEEDS_SCHEDULE and not rounds)
        found.append((test, claimed, 0.5 if waits else claimed, "promised" if waits else "shown", row["proof"]))
    return found


def scores(found):
    """{area: (counted, claimed)}. A test nobody claims counts 0."""
    out = {name: [0.0, 0.0] for name in AREAS.values()}
    for test, claimed, counted, _, _ in found:
        out[AREAS[test[0]]][0] += counted
        out[AREAS[test[0]]][1] += claimed
    return {name: tuple(pair) for name, pair in out.items()}


def churn(day):
    version = registry.live("churn")
    if version is None:
        return False, "no version is live in this copy"
    if not registry.approved("churn", version):
        return False, f"version {version} is live and no second person approved it"
    months = retrain.age(version, day)
    if months > retrain.MAX_AGE:
        return False, f"version {version} learnt nothing for {months} months (limit {retrain.MAX_AGE})"
    late = [says for level, says, _ in watch.outcomes(day[:7], day) if level != "log"]
    if late:
        return False, f"version {version}: {late[0]}"
    return True, f"version {version} is live, approved, {months} months old; a person must step up any new one"


def tagger():
    version = registry.live("tagger")
    if version is None:
        return False, "no version is live"
    (path, mark), = registry.record("tagger", version)["files"].items()
    if not Path(path).exists() or registry.fingerprint(path) != mark:
        return False, f"version {version}: its model file is not here or is not the one recorded"
    return True, f"version {version} is the recorded file; nobody watches its answers"


def usher():
    (_, ok, words), = gate.usher()
    return ok, f"launch check: {words}"


def main(args):
    day = args[0] if args else os.environ.get("BOOTH_TODAY") or date.today().isoformat()
    date.fromisoformat(day)
    if not CLAIMS.exists():
        print(f"{CLAIMS.as_posix()} is not there: nothing is claimed, so nothing is ready")
        return 2
    with CLAIMS.open(encoding="utf-8", newline="") as file:
        claims = list(csv.DictReader(file))
    github = GITHUB.exists() and GITHUB.read_text(encoding="utf-8").strip().startswith("https://github.com/")
    rounds = scheduled_rounds()
    good = run_tests({item for items in PROOF.values() for item in items if item.startswith("tests/")})
    found = judge(claims, good, github, rounds)
    print(f"launch check as on {day}")
    print(f"GitHub run of checks.yml: {GITHUB.read_text(encoding='utf-8').strip() if github else 'none on record, so its points stay promised'}")
    print(f"rounds started by the schedule: {rounds}")
    for name in AREAS.values():
        counted, claimed = scores(found)[name]
        print(f"\n{name}: {counted:g} of 7 shown, {claimed:g} claimed")
        for test, _, got, word, _ in found:
            if AREAS[test[0]] == name:
                print(f"  {test}  {got:<3g}  {word:8}  {PROOF[test][0].split('#')[0]}")
    counted, claimed = map(min, zip(*scores(found).values()))
    print(f"\nReadiness Score, the lowest area: {counted:g} shown, {claimed:g} claimed")
    print("\nmay it serve?")
    verdicts = {"churn": churn(day), "tagger": tagger(), "usher": usher()}
    for name, (ok, words) in verdicts.items():
        print(f"  {name:7} {'yes' if ok else 'NO '}  {words}")
    if any(word == "MISSING" for *_, word, _ in found):
        return 2
    return 0 if all(ok for ok, _ in verdicts.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
