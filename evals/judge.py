"""How far to believe a model that marks answers: its verdicts against a second reader's labels.

    python -m evals.judge

The verdicts in evals/verdicts.csv are a real run of SmolLM3-3B on the 200 traces. The labels in
data/traces-labels.csv were written by an AI model and no person has checked them: replace them with your own.
"""
import csv
import sys

LABELS, VERDICTS = "data/traces-labels.csv", "evals/verdicts.csv"


def rates(pairs):
    """(share of good answers it passes, share of bad answers it catches). pairs: (is good, judge says good)."""
    good = [said for is_good, said in pairs if is_good]
    bad = [said for is_good, said in pairs if not is_good]
    if not good or not bad:
        raise ValueError("the labels need both good and bad answers")
    return sum(good) / len(good), sum(not said for said in bad) / len(bad)


def right_share(passed, good_passed, bad_caught):
    """The share of answers that are really good, worked back from the share the judge passed (Rogan and Gladen).
    None when the judge is no better than a coin."""
    better_than_chance = good_passed + bad_caught - 1
    if better_than_chance <= 0.05:
        return None
    return min(1.0, max(0.0, (passed + bad_caught - 1) / better_than_chance))


def main():
    try:
        with open(LABELS, encoding="utf-8", newline="") as file:
            labels = {row["trace"]: row["good"] == "yes" for row in csv.DictReader(file)}
        with open(VERDICTS, encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        for column in ("verdict_first", "reason_first"):
            read = [r for r in rows if r[column] in ("yes", "no")]
            half, rest = [[(labels[r["trace"]], r[column] == "yes") for r in read if int(r["trace"][1:]) % 2 == odd]
                          for odd in (1, 0)]
            passed_good, caught_bad = rates(half)
            honest = right_share(sum(s for _, s in rest) / len(rest), passed_good, caught_bad)
            print(f"{column:<14} passes {passed_good:.2f} of good, catches {caught_bad:.2f} of bad, "
                  f"unreadable {len(rows) - len(read)}")
            print(f"{'':<14} right share of the other half: worked back "
                  f"{'cannot say' if honest is None else f'{honest:.2f}'}, labels say {sum(g for g, _ in rest) / len(rest):.2f}")
    except (OSError, ValueError, KeyError) as error:
        print(f"NOT JUDGED: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
