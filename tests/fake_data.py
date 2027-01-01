"""Made-up months for the checks that run on every change. No real viewer is in them.

Every month carries the awkward rows that have hurt us: a blank age, blank hours, age 0, zero hours,
a yearly fee, a plan nobody has seen. The first rows of each month are those, on purpose.
"""
import random
from pathlib import Path

import pandas as pd

FEES = {"Mobile": 179, "Basic": 249, "Premium": 649, "Premium Annual": 6499}
MONTHS = [f"2026-{m:02d}" for m in range(1, 13)] + ["2027-01"]


def month(name, rows=200, seed=0):
    draw = random.Random(f"{seed} {name}")
    table = []
    for i in range(rows):
        plan = draw.choice(list(FEES))
        away, failed = draw.choice([0, 1, 3, 6, 12, 40, 90]), draw.choice([0] * 12 + [1, 2, 3])
        risk = 0.02 + 0.004 * away + 0.12 * failed
        table.append({
            "viewer": f"T{name[:4]}{i:03d}" if name < "2027" else f"V21{i:04d}",
            "household": f"H{i:05d}", "plan": plan, "fee": FEES[plan], "profiles": draw.randint(1, 4),
            "age": draw.randint(16, 70), "city": draw.choice(["Pune", "Nairobi", "Lisbon"]),
            "device": draw.choice(["phone", "laptop", "smart-tv"]), "signup_date": "2025-03-01",
            "hours_watched": round(draw.uniform(0, 40), 1), "days_since_visit": away,
            "support_tickets": draw.choice([0, 0, 0, 1, 4]), "payment_failures": failed,
            "promo_code": "", "cancelled": int(draw.random() < risk),
        })
    table[0].update(age=None)
    table[1].update(hours_watched=None)
    table[2].update(age=0, hours_watched=0.0, days_since_visit=90)
    table[3].update(plan="Premium Annual", fee=6499, payment_failures=3)
    if name >= "2027":
        table[4].update(plan="Student", fee=99)
    return pd.DataFrame(table)


def write(folder):
    """All thirteen months under folder/data/accepted."""
    home = Path(folder) / "data/accepted"
    home.mkdir(parents=True, exist_ok=True)
    for name in MONTHS:
        month(name).to_csv(home / f"{name}.csv", index=False, lineterminator="\n")
