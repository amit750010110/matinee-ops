"""What the churn model must do, whatever its score: run with `python -m pytest -q`."""
import pandas as pd
import pytest

from src.booth.gate import answered, chance
from src.booth.pipeline import CAT, NUM, months, train

MODEL = train(months("2026-01", "2026-11"), 1.0)
ROWS = answered("2026-12", "2026-12")


def push(model, column, by):
    """How each viewer's chance moves when one thing about them changes."""
    return chance(model, ROWS.assign(**{column: ROWS[column] + by})) - chance(model, ROWS)


def test_columns_it_does_not_read_change_nothing():
    renamed = ROWS.assign(viewer="someone else", promo_code="FREEWEEK")
    assert (chance(MODEL, renamed) == chance(MODEL, ROWS)).all()


@pytest.mark.parametrize("column,by", [("payment_failures", 1), ("support_tickets", 1), ("days_since_visit", 14)])
def test_trouble_never_lowers_the_chance(column, by):
    assert push(MODEL, column, by).min() >= 0


def test_watching_more_never_raises_it():
    assert pd.Series(push(MODEL, "hours_watched", 10)).max() <= 0


def test_an_empty_account_still_gets_a_chance():
    empty = pd.DataFrame([{column: float("nan") for column in NUM + CAT}]).astype({column: object for column in CAT})
    assert 0 < chance(MODEL, empty)[0] < 1


def test_the_days_test_can_fail():
    july = train(answered("2027-07", "2027-07"), 1.0)     # that month's days were counted from the wrong end
    assert push(july, "days_since_visit", 14).max() < 0
