"""The gate must stop the three models we planted, and must let a healthy one through."""
import pandas as pd
import pytest

from src.booth import pipeline
from src.booth.gate import answered, judge, main, usher, waive
from src.booth.pipeline import NUM, months, train

LIVE_ROWS = months("2026-01", "2026-11")
LIVE = train(LIVE_ROWS, 1.0)
JUNE = answered("2027-06", "2027-06")


def failed(model, rows=JUNE):
    return [check for check, ok, _ in judge(model, LIVE, rows, "2027-06") if not ok]


def test_a_healthy_retrain_goes_out():
    model, may = train(answered("2027-02", "2027-04"), 1.0), answered("2027-05", "2027-05")
    assert [check for check, ok, _ in judge(model, LIVE, may, "2027-05") if not ok] == []


def test_a_group_that_stops_getting_offers_is_stopped():
    # March to May passes every other check, and reaches none of the Student viewers who leave in June
    assert failed(train(answered("2027-03", "2027-05"), 1.0)) == ["offers by group"]


def test_a_feature_that_is_the_answer_is_stopped(monkeypatch):
    # only people who left have a reason, so "did they give one?" is the answer itself
    rows = LIVE_ROWS.assign(gave_reason=LIVE_ROWS.cancel_reason.notna().astype(int))
    monkeypatch.setattr(pipeline, "NUM", NUM + ["gave_reason"])
    monkeypatch.setattr("src.booth.features.NUM", NUM + ["gave_reason"])
    assert failed(train(rows, 1.0)) == ["columns"]


def test_inflated_chances_are_stopped():
    tripled = pd.concat([LIVE_ROWS] + [LIVE_ROWS[LIVE_ROWS.cancelled == 1]] * 2, ignore_index=True)
    assert failed(train(tripled, 1.0)) == ["believable chances"]


def test_a_model_worse_for_one_group_is_stopped():
    assert failed(train(months("2026-09", "2026-11"), 1.0)) == ["groups"]


def test_shifted_answers_are_stopped():
    shifted = LIVE_ROWS.assign(cancelled=LIVE_ROWS.cancelled.shift(1, fill_value=0).astype(int))
    assert "beats the simple rule" in failed(train(shifted, 1.0))


def test_no_model_and_no_rows_are_not_a_yes():
    assert failed(None) == ["model"]
    assert failed(LIVE, JUNE.iloc[:0]) == ["test rows"]


def test_a_month_it_learnt_from_cannot_judge_it():
    assert main(["churn", "2027-03", "2027-06", "2027-06"]) == 2
    assert main(["columns", "2026-06"]) == 2


def test_who_may_overrule():
    results = [("columns", False, "x"), ("groups", False, "Premium down")]
    assert waive(results, "groups", "daniel", "a fix ships on Monday", "ira")[1][1]
    for check, who, why in [("columns", "daniel", "trust me"), ("groups", "ira", "mine is fine"), ("groups", "daniel", " ")]:
        with pytest.raises(ValueError):
            waive(results, check, who, why, "ira")


def test_usher_gets_a_no():
    assert not usher()[0][1]
    assert not usher("reports/nothing-here.txt")[0][1]
