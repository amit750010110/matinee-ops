"""Training and scoring must get the same number. Run with `python -m pytest -q`."""
import pandas as pd
import pytest
from conftest import signed

from src.booth import registry
from src.booth.features import compare, hours_30d, latest, read, read_events, training_table

NOW = pd.Timestamp("2027-04-10 09:00")
EVENTS = pd.DataFrame(
    [("ana", "2027-03-11 09:00", "2027-03-11 09:05", 10),      # exactly 30 days before: counts
     ("ana", "2027-03-11 08:59", "2027-03-11 09:05", 500),     # a minute older: does not
     ("ana", "2027-04-02 20:00", "2027-04-02 20:05", 60),
     ("ana", "2027-04-02 20:00", "2027-04-02 20:09", 45),      # two screens at one moment: both
     ("ana", "2027-04-08 21:00", "2027-04-12 07:00", 90),      # arrived after the question
     ("ana", "2027-04-10 09:00", "2027-04-10 09:00", 30),      # at the moment of the question
     ("ben", "2027-01-05 10:00", "2027-01-05 10:05", 40)],     # seen once, long ago
    columns=["viewer", "watched_at", "arrived_at", "minutes"],
).astype({"watched_at": "datetime64[ns]", "arrived_at": "datetime64[ns]"})
ASKS = pd.DataFrame({"viewer": ["ana", "ben", "cy"], "asked_at": NOW})


def expected(values):
    assert values[0] == pytest.approx(115 / 60)    # ana: 10 + 60 + 45
    assert values[1] == 0                          # ben: watched nothing in the window
    assert pd.isna(values[2])                      # cy: never seen


def test_training_gets_the_promised_values():
    expected(training_table(EVENTS, ASKS).hours_30d.tolist())


def test_scoring_gets_the_promised_values():
    expected(latest(EVENTS, ["ana", "ben", "cy"], NOW).hours_30d.tolist())


def test_both_agree_on_the_real_events():
    events = read_events()
    asks = pd.read_csv("data/asked.csv", parse_dates=["asked_at"]).head(60)
    for moment, group in asks.groupby("asked_at"):
        served = latest(events, group.viewer, moment)
        assert served.hours_30d.tolist() == hours_30d(events, group).tolist()


def test_an_old_value_is_not_used_and_zero_is_not_blank():
    table = latest(EVENTS, ["ana", "ben", "cy"], NOW)
    assert read(table, "ben", NOW) == (0.0, "ok")
    assert read(table, "cy", NOW) == (None, "never computed")
    assert read(table, "ana", NOW + pd.Timedelta(hours=48))[1] == "ok"
    assert read(table, "ana", NOW + pd.Timedelta(hours=49)) == (None, "too old")


def test_compare_finds_a_value_computed_another_way():
    served = latest(EVENTS, ["ana", "ben"], NOW)
    assert compare(served, EVENTS).empty
    served.loc[0, "hours_30d"] = 235 / 60          # as if someone summed the whole file
    assert compare(served, EVENTS).viewer.tolist() == ["ana"]


def test_a_model_registered_before_the_definition_changed_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "MODELS", tmp_path)
    (tmp_path / "churn").mkdir()
    (tmp_path / "churn" / "m.bin").write_bytes(b"a model")
    registry.register("churn", "ira", "test", [tmp_path / "churn" / "m.bin"], features="an older one")
    registry.move("churn", signed(1), "ira", "test", expected=None)
    with pytest.raises(ValueError, match="features.py has changed"):
        registry.predict("2027-01")
