"""Delete one viewer from this folder, and prove it. A viewer can have more than one id: name them all.

    python -m src.booth.forget V210005 u6569 --who daniel     delete, then look again
    python -m src.booth.forget --check                        is anybody on the list back?

Exit 0: no copy left here. 1: a copy is left. 2: nothing could be judged.
It cannot reach Git's history, a DVC remote, backups, another company's logs or what a model has learnt.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

from src.booth import trail

LIST = Path("reports/forgotten.txt")          # a hash of each id: enough to notice it coming back
SKIP = {".git", "src", "tests", "__pycache__"}
HEAD = "# One line for each deleted id: the first 16 characters of its SHA-256. Short ids can be guessed from it.\n"
ID = re.compile(r"\b(?:V\d{5,6}|u\d{4})\b")                  # what a person may name
KEPT = re.compile(r"\b(?:V\d{5,6}|u\d{4}|q\d{3,})\b")          # ... and what the list remembers


def hashed(viewer):
    return hashlib.sha256(viewer.encode()).hexdigest()[:16]


def files():
    return sorted(p for p in Path(".").rglob("*") if p.is_file() and not SKIP & set(p.parts))


def find(ids):
    """{file: lines that name one of these ids}. Every file is read, caches and logs too."""
    wanted = re.compile(rb"\b(?:" + b"|".join(re.escape(i).encode() for i in ids) + rb")\b")
    counts = {p.as_posix(): sum(1 for line in p.read_bytes().split(b"\n") if wanted.search(line)) for p in files()}
    return {path: n for path, n in counts.items() if n}


def their_traces(ids):
    """Trace ids of these viewers. The words they typed travel under the trace id, without the viewer's."""
    found = set()
    for path in [Path("data/traces.jsonl"), Path("logs/traces.jsonl")]:
        if path.exists():
            for line in path.read_text(encoding="utf-8").split("\n"):
                if line.strip() and json.loads(line).get("viewer") in ids:
                    found.add(json.loads(line)["trace"])
    return found


def erase(names):
    """Drop the lines from every table and log. Other kinds of file are left for a person to look at."""
    wanted = re.compile(rb"\b(?:" + "|".join(re.escape(n) for n in names).encode() + rb")\b")
    for path in files():
        if path.suffix in (".csv", ".jsonl") and ".dvc" not in path.parts and path != trail.LOG:
            lines = path.read_bytes().splitlines(keepends=True)
            left = [line for line in lines if not wanted.search(line)]
            if len(left) < len(lines):
                path.write_bytes(b"".join(left))


def listed():
    return {line for line in LIST.read_text(encoding="utf-8").split("\n") if line and not line.startswith("#")}


def check():
    if not LIST.exists():
        print(f"NOT JUDGED: {LIST.as_posix()} is not there")
        return 2
    gone = listed()
    back = []
    for path in files():
        if any(hashed(i) in gone for i in set(KEPT.findall(path.read_bytes().decode("utf-8", "ignore")))):
            back.append(path.as_posix())
    for path in back:
        print(f"BACK   {path}")
    print(f"{len(back)} files name somebody we deleted" if back else "nobody we deleted is back")
    return 1 if back else 0


def main(args):
    if args == ["--check"]:
        return check()
    if len(args) < 3 or args[-2] != "--who" or not all(ID.fullmatch(i) for i in args[:-2]):
        print("say whom, and who is doing it: forget V210005 u6569 --who daniel")
        return 2
    ids, who = args[:-2], args[-1]
    names = ids + sorted(their_traces(ids))          # read before anything is removed
    before = find(names)
    erase(names)
    old = listed() if LIST.exists() else set()
    LIST.parent.mkdir(parents=True, exist_ok=True)
    LIST.write_text(HEAD + "".join(f"{h}\n" for h in sorted(old | {hashed(n) for n in names})), encoding="utf-8", newline="\n")
    left = find(names)
    for path, n in sorted(before.items()):
        print(f"{'LEFT   ' if path in left else 'cleared'} {n:>3} line(s)  {path}")
    print(f"before: {sum(before.values())} lines in {len(before)} files, after: {sum(left.values())} in {len(left)}")
    print("not checked from here: Git history, the DVC remote, backups, providers, trained models")
    trail.add(who, "deleted a viewer", "the viewer asked", f"{len(before)} files before, {len(left)} after")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
