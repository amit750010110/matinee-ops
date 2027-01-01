"""The same questions every night, compared with the answers a person read and kept.

    python -m evals.nightly --url http://127.0.0.1:9500/v1                ask a model server
    python -m evals.nightly --url http://127.0.0.1:9500/v1 --record ira   keep these answers (read them first)
    python -m evals.nightly --answers today.json                          judge answers saved earlier

Exit 0: every answer is the one on record. 1: an answer changed. 2: something got no answer, nothing is settled.
"""
import http.client
import json
import sys
import urllib.request
from pathlib import Path

from src.booth import registry, trace

HERE = Path("evals")


def questions():
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    return {row["id"]: row["message"] for row in map(json.loads, filter(str.strip, lines))}


def ask(url, message, prompt):
    """One answer from a server that speaks the chat completions shape, or None."""
    settings = prompt["settings"]
    body = {"model": "usher", "temperature": settings["temperature"], "max_tokens": settings["max_new_tokens"],
            "chat_template_kwargs": {"enable_thinking": settings["thinking"]},
            "messages": [{"role": "system", "content": prompt["text"].strip()}, {"role": "user", "content": message}]}
    request = urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return json.load(reply)["choices"][0]["message"]["content"].strip() or None
    except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None


def traced(url, number, message, prompt):
    """ask, inside a span: a slow or silent question leaves a record of what happened."""
    with trace.span("usher.nightly", question=number, input=message) as step:
        step["reply"] = ask(url, message, prompt)
        if step["reply"] is None:
            step["status"] = "error"
    return step["reply"]


def action(text):
    """The action on the first line, or None if a program could not read it."""
    try:
        found = json.loads(text.strip().partition("\n")[0])
        return found if isinstance(found, dict) and "action" in found else None
    except ValueError:
        return None


def compare(kept, today, asked):
    """(unanswered, changed, changed in what a program would do)"""
    missing = [i for i in asked if not today.get(i) or not kept.get(i)]
    changed = [i for i in asked if i not in missing and today[i] != kept[i]]
    acts = [i for i in changed if action(today[i]) != action(kept[i])]
    return missing, changed, acts


def main(args):
    options = dict(zip(args[::2], args[1::2]))
    try:
        asked = questions()
        if not asked:
            raise ValueError("no questions")
        best = registry.live("usher-prompt", "best")
        if "--url" in options:
            prompt = registry.record("usher-prompt", best)
            today = {i: traced(options["--url"], i, message, prompt) for i, message in asked.items()}
        elif "--answers" in options:
            today = json.loads(Path(options["--answers"]).read_text(encoding="utf-8"))
        else:
            print("NOT JUDGED: nothing to ask. Give --url or --answers.")
            return 2
        if "--record" in options:
            silent = [i for i in asked if not today.get(i)]
            if silent:
                print(f"NOT RECORDED: no answer to {len(silent)} of {len(asked)}")
                return 2
            registry.write_json(HERE / "recorded.json", {"prompt": best, "who": options["--record"], "answers": today})
            print(f"recorded {len(today)} answers for prompt {best}")
            return 0
        record = json.loads((HERE / "recorded.json").read_text(encoding="utf-8"))
        missing, changed, acts = compare(record["answers"], today, asked)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"NOT JUDGED: {error}")
        return 2
    if record["prompt"] != best:
        print(f"note: the answers were recorded with prompt {record['prompt']}, best is now {best}")
    print(f"{len(asked)} questions: {len(asked) - len(missing) - len(changed)} the same, "
          f"{len(changed)} changed ({len(acts)} in the action), {len(missing)} not answered or not recorded")
    for i in changed:
        print(f"  {i}  was: {record['answers'][i]!r}\n        now: {today[i]!r}")
    return 2 if missing else 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
