"""Each watcher must speak up, and silence must never read as all well."""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from conftest import signed

from src.booth import router, watch

ROOT = Path.cwd()
JULY = "2027-07"


@pytest.fixture
def booth(tmp_path, monkeypatch):
    """A throwaway copy of the project with version 1 live."""
    for name in ("data", "params.yaml", "src"):
        source = ROOT / name
        (shutil.copytree if source.is_dir() else shutil.copy)(source, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOOTH_MONTH", JULY)
    (tmp_path / "models/churn").mkdir(parents=True)
    router.switch("model", "test", "setting up")
    from src.booth import registry
    registry.move("churn", signed(registry.register_churn("ira", "first")), "ira", "first", expected=None)
    return tmp_path


def line(viewer, chance=0.1, ms=12, **more):
    watch.note(**{"viewer": viewer, "version": 1, "source": "model", "chance": chance,
                  "offer": chance is not None and chance > 0.2, "ms": ms, "mb": 200, "blank": []} | more)


def levels(alarms):
    return [level for level, *_ in alarms]


def test_no_requests_is_its_own_alarm_and_not_all_well(booth):
    (alarm,) = watch.service(JULY, "2027-07-31")
    assert alarm[0] == "ticket" and "cannot be seen" in alarm[1]


def test_refusals_and_fallbacks_are_counted(booth):
    for n in range(20):
        line(f"V{n}")
    watch.note(status=422, wrong=["age"])
    watch.note(version=None, source="rule", chance=None, offer=True, ms=1, mb=200, blank=[], viewer="V99")
    watch.note(version=None, source="rule", chance=None, offer=True, ms=1, mb=200, blank=[], viewer="V98")
    said = " / ".join(text for _, text, _ in watch.service(JULY, "2027-07-31"))
    assert "refused (age)" in said and "did not come from the model" in said


def test_a_damaged_line_is_counted_and_does_not_stop_the_watcher(booth):
    line("V1")
    with (watch.SERVED / f"{JULY}.jsonl").open("a") as out:
        out.write('{"viewer": "V2", "ch')
    assert watch.served(JULY)[-1] == {"status": "damaged"}


def test_a_blank_or_impossible_score_pages(booth):
    line("V1")
    line("V2", chance=None)
    line("V3", chance=1.7)
    assert watch.answers(JULY, "")[0][:2] == ("page", "2 answers have a blank or impossible score")


def test_the_broken_july_file_pages(booth):
    assert watch.data(JULY, "")[0][0] == "page"


def test_too_many_offers_stops_the_challenger(booth, monkeypatch):
    monkeypatch.setattr(router.gate, "main", lambda args: 0)
    router.start("2027-03", "2027-05", "2027-06", "ira", "newer months")
    router.step("ira", "go", expected=0)
    for n in range(150):
        line(f"V{n}", chance=0.3)
    assert any("rollback complete" in text for _, text, _ in watch.answers(JULY, ""))
    assert router.state()["challenger"] is None


def test_outcomes_join_by_the_month_predicted_and_say_when_none_are_in(booth):
    from src.booth import registry
    registry.predict("2027-06")
    assert "no answers" in watch.outcomes(JULY, "2027-06-30")[0][1]
    alarms = watch.outcomes(JULY, "2027-07-02")
    assert alarms[0][1] == "2027-06: answers for 2000 of 2000 predictions"
    assert any("Nairobi" in text for _, text, _ in alarms)


def test_a_watcher_that_breaks_says_so_and_the_others_still_look(booth, monkeypatch):
    line("V1")
    monkeypatch.setattr(watch, "WATCHERS", [watch.service, lambda m, t: 1 / 0])
    found, code = watch.night(JULY, "2027-07-31")
    assert code == 2 and "watcher itself failed" in found[-1][2] and found[0][1] == "service"


def test_the_watcher_has_a_heartbeat(booth):
    assert not watch.alive()
    watch.night(JULY, "2027-07-31")
    assert watch.alive() and not watch.alive(now=4e9)


def test_a_log_that_cannot_be_written_never_breaks_an_answer(booth, capsys):
    watch.SERVED.parent.mkdir(exist_ok=True)
    watch.SERVED.write_text("a file where a folder should be")
    watch.note(viewer="V1")
    assert "cannot write" in capsys.readouterr().err
