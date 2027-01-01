"""What happened inside one request: spans, masking, and what we keep.

    with span("usher.answer", input=message):        the request, the root span
        with span("model") as step:                  a step inside it
            step["tokens_out"] = 48

    python -m src.booth.trace keep data/traces.jsonl     mask recorded requests and keep some of them
    python -m src.booth.trace show q122                  one kept request, step by step
    python -m src.booth.trace prune 2027-03-20 30        drop traces older than 30 days
"""
import contextvars
import hashlib
import json
import re
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

LOG = Path("logs/traces.jsonl")
SLOW_MS, SLOW_STEP_MS = 6000, {"search": 1000}
ONE_IN, MAX_CHARS = 10, 1500
PRIVATE = [                                          # the order matters: a bank number also holds card-like digits
    ("[rights holder]", r"(?<=Rights: )[^\n]*"),     # our own film notes put a name and contacts after "Rights:"
    ("[email]", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    ("[bank]", r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b"),
    ("[card]", r"\b\d(?:[ -]?\d){12,18}\b"),
    ("[phone]", r"\+\d(?:[ -]?\d){7,14}"),
]
CURRENT = contextvars.ContextVar("span", default=None)


def mask(value):
    """A copy with private details replaced. Patterns find shapes: a name in a sentence stays."""
    if isinstance(value, dict):
        return {key: mask(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(item) for item in value]
    if value is None or isinstance(value, (bool, float)) or isinstance(value, int) and abs(value) < 10**12:
        return value
    text = str(value)
    for label, pattern in PRIVATE:
        text = re.sub(pattern, label, text)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + " [cut]"


def reason(record):
    """Why to keep this request, and how many requests it stands for. Decided after it has ended."""
    spans = record["spans"]
    if not spans or any(s["status"] != "ok" for s in spans):
        return "error", 1
    if spans[0]["ms"] >= SLOW_MS or any(s["ms"] >= SLOW_STEP_MS.get(s["name"], float("inf")) for s in spans):
        return "slow", 1
    if int(hashlib.sha256(record["trace"].encode()).hexdigest(), 16) % ONE_IN == 0:
        return "sample", ONE_IN
    return None, 0


def write(record, log=LOG):
    """Mask, then write. A trace that cannot be written must never break the request."""
    try:
        why, weight = reason(record)
        if why:
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(mask({**record, "kept": why, "weight": weight}), ensure_ascii=False) + "\n")
        return why
    except Exception as error:
        print(f"trace not written: {type(error).__name__}: {error}", file=sys.stderr)
        return None


@contextmanager
def span(name, log=LOG, **fields):
    """One step. Inside another span it becomes its child, and nobody passes an id around."""
    parent = CURRENT.get()
    spans, zero = (parent["spans"], parent["zero"]) if parent else ([], time.perf_counter())
    start = time.perf_counter()
    record = {"id": len(spans) + 1, "parent": parent["id"] if parent else None, "name": name,
              "start": round(1000 * (start - zero), 1), "status": "ok", **fields}
    spans.append(record)
    token = CURRENT.set({"id": record["id"], "spans": spans, "zero": zero})
    try:
        yield record
    except BaseException as error:                    # a cancelled request is an error here too
        record.update(status="error", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        record["ms"] = round(1000 * (time.perf_counter() - start), 1)
        CURRENT.reset(token)
        if parent is None:
            write({"trace": uuid.uuid4().hex[:12], "when": f"{datetime.now():%Y-%m-%d %H:%M}", "spans": spans}, log)


def read(log=LOG):
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").split("\n") if line.strip()]


def prune(today, days, log=LOG):
    """Keep `days` days. Returns how many traces were dropped."""
    oldest = f"{datetime.fromisoformat(today) - timedelta(days=days):%Y-%m-%d}"
    rows = read(log)
    left = [row for row in rows if row["when"][:10] >= oldest]
    if len(left) < len(rows):
        log.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in left), encoding="utf-8", newline="\n")
    return len(rows) - len(left)


def main(args, log=LOG):
    command, args = args[0] if args else "", args[1:]
    if command == "keep" and args:
        have, kept, seen = {row["trace"] for row in read(log)}, {}, 0
        for record in read(Path(args[0])):
            seen += 1
            if record["trace"] not in have:
                why = write(record, log)
                kept[why] = kept.get(why, 0) + bool(why)
        counts = ", ".join(f"{why} {n}" for why, n in sorted((k, v) for k, v in kept.items() if k))
        print(f"read {seen} requests | newly kept {sum(kept.values())}: {counts or 'none'} | {log.as_posix()}")
        return 0 if seen else 2
    if command == "show" and args:
        found = [row for row in read(log) if row["trace"] == args[0]]
        if not found:
            print(f"no kept trace {args[0]}")
            return 1
        row = found[0]
        print(f"{row['trace']}  {row['when']}  kept: {row['kept']}  stands for {row['weight']}")
        for step in row["spans"]:
            indent = "" if step["parent"] is None else "  "
            print(f"{indent}{step['name']:<14}{step['ms']:>9.1f} ms  {step['status']}  {step.get('error', '')}".rstrip())
        print("input:", row.get("input") or row["spans"][0].get("input"))
        return 0
    if command == "prune" and len(args) == 2:
        print(f"dropped {prune(args[0], int(args[1]), log)} traces older than {args[1]} days")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
