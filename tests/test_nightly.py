"""A round nobody watches must judge what landed, and must say once when a person is wanted."""
import csv

import pytest
from fake_data import month

from src.booth import nightly


@pytest.fixture
def booth(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOOTH_TODAY", "2027-01-31")
    for folder in ("data/accepted", "data/inbox"):
        (tmp_path / folder).mkdir(parents=True)
    month("2026-12").to_csv("data/accepted/2026-12.csv", index=False, lineterminator="\n")
    return tmp_path


def land(booth, text, name="2027-01.csv"):
    (booth / "data/inbox" / name).write_text(text, encoding="utf-8")


def test_an_empty_file_is_stopped_and_said_once(booth):
    land(booth, "")
    first = nightly.one_round("schedule")
    assert any("the file is empty" in line for line in first)
    assert not list((booth / "data/inbox").iterdir())                 # judged once, then moved
    assert (booth / "data/incoming/2027-01.csv").exists()
    land(booth, "")                                                   # the same trouble again
    assert not any("the file is empty" in line for line in nightly.one_round("schedule"))
    assert (booth / "data/incoming/2027-01.2.csv").exists()           # and nothing that arrived is lost


def test_every_round_leaves_a_line(booth):
    nightly.one_round("schedule")
    nightly.one_round()
    with open("reports/watch-log.csv", encoding="utf-8") as file:
        assert [row["started_by"] for row in csv.DictReader(file)] == ["schedule", "person"]


def test_a_good_file_raises_no_file_alarm(booth):
    good = month("2027-01").drop(columns="cancelled").replace({"plan": {"Student": "Basic"}})   # no news in it
    land(booth, good.to_csv(index=False, lineterminator="\n"))
    assert not any(line.startswith("file ") for line in nightly.one_round())
    assert (booth / "data/accepted/2027-01.csv").exists()
