"""How big a server, how many, and what do they cost? Arithmetic on deploy/load.json, and nothing else.

    python deploy/loadplan.py            print the plan
    python deploy/loadplan.py write      also write reports/load-plan.md
"""
import json
import math
import sys
from pathlib import Path

GB = 1024 ** 3


def read(path="deploy/load.json"):
    """Every number must be there and above zero. A blank or a zero would give a small, cheerful, wrong plan."""
    found = json.loads(Path(path).read_text(encoding="utf-8"))
    for group, values in found.items():
        for name, value in values.items():
            if name == "source":
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{path}: {group}.{name} must be a number above zero, not {value!r}")
    return found


def plan(load):
    card, model, traffic, price = load["card"], load["model"], load["traffic"], load["price"]
    room = (card["memory_gb"] - card["server_needs_gb"]) * GB - model["weights_bytes"]
    if room <= 0:
        raise ValueError("the weights do not fit on this card")
    chats = int(room // (model["cache_bytes_per_token"] * model["tokens_per_chat"]))
    if chats < 1:
        raise ValueError("no room for even one conversation")
    average = traffic["subscribers"] * traffic["messages_per_subscriber_month"] / (30 * 24 * 3600)
    peak = max(average * traffic["peak_times_average"], traffic["peak_seen_per_second"])
    usable = model["answers_per_second"] * model["use_at_most"]
    for_load = math.ceil(peak / usable)
    copies = max(for_load, traffic["copies_at_least"]) + traffic["spare_copies"]
    month = copies * 30 * 24 * price["card_per_hour"]
    tokens = average * 30 * 24 * 3600
    call = tokens * (model["tokens_in"] * price["api_in_per_million"] + model["tokens_out"] * price["api_out_per_million"]) / 1e6
    return {"chats": chats, "average": average, "peak": peak, "usable": usable, "for_load": for_load,
            "copies": copies, "month": month, "call": call}


def report(load, p):
    t, m = load["traffic"], load["model"]
    return f"""# Load plan: Usher

Usher is **not live**: its launch check says no. This page is what serving it would take.
Made by `python deploy/loadplan.py write` from `deploy/load.json`.

| | |
|---|---|
| subscribers | {t["subscribers"]:,} |
| messages a subscriber sends in a month (assumed) | {t["messages_per_subscriber_month"]} |
| requests a second, average | {p["average"]:.2f} |
| requests a second, peak planned for | {p["peak"]:.1f} |
| conversations one card can hold at {m["tokens_per_chat"]:,} tokens each | {p["chats"]} |
| requests a second one copy may carry | {p["usable"]:.1f} |
| copies needed for the load | {p["for_load"]} |
| copies we would run, with the spare | {p["copies"]} |
| rented cards, a 30-day month, on all the time | ${p["month"]:,.0f} |
| the same tokens bought from a hosted model | ${p["call"]:,.2f} |

The hosted model is a different, larger model than Usher, so the last line compares bills, not answers.
Prices are list prices with their date in `deploy/load.json`. Nothing was rented or bought.

**Measure again** when the model, the prompt, the server or the card changes.
"""


if __name__ == "__main__":
    load = read()
    text = report(load, plan(load))
    print(text, end="")
    if sys.argv[1:] == ["write"]:
        Path("reports").mkdir(exist_ok=True)
        Path("reports/load-plan.md").write_text(text, encoding="utf-8", newline="\n")
