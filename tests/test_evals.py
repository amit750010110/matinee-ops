"""The gate must refuse what it should, judge nothing when it cannot see, and never pass silence."""
import json
from pathlib import Path

import pytest

from evals import gate, judge, live
from evals.checks import faults

PLAN = "We have 2 hours. Choose from: One (70 min), Two, Again (50 min), Three (90 min)"
GOOD = ('{"action": "plan_night", "films": ["One", "Two, Again"], "minutes": 120}\n'
        "That's 2 hours, with 0 minutes to spare.")


def test_a_good_plan_has_no_faults():
    assert faults(PLAN, None, GOOD) == []


@pytest.mark.parametrize("answer, fault", [
    ("", "no JSON"), ('{"action": "none"}', "empty reply"), ('{"action": "dance"}\nSure.', "unknown action"),
    ('{"action": "pause_plan", "days": 60}\nPaused.', "bad field"),
    ('{"action": "plan_night", "films": ["Three", "One"], "minutes": 160}\nEnjoy.', "too long"),
    ('{"action": "plan_night", "films": [], "minutes": 0}\nEnjoy.', "no films picked"),
    ('{"action": "none"}\nHello. Hello.', "repeats itself"),
    (GOOD.replace("with 0 minutes", "with 30 minutes"), "wrong spare time")])
def test_each_fault_is_named(answer, fault):
    assert fault in faults(PLAN, None, answer)


@pytest.fixture
def cases(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("data").mkdir()
    right = {"kind": "action", "gold": {"action": "none"}}
    rows = [{"case": f"g{i}", "hidden": i == 4, "input": "hi", "notes": None, "right": right} for i in range(1, 5)]
    Path(gate.CASES).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    Path("p.txt").write_text("Be Usher.", encoding="utf-8")
    return rows


def record(name, answers):
    body = {"prompt": "p.txt", "prompt_sha": gate.fingerprint("p.txt"), "answers": answers}
    Path(name).write_text(json.dumps(body), encoding="utf-8")


YES, NO = '{"action": "none"}\nHello.', '{"action": "reset_password"}\nSent.'


def test_all_right_goes_and_one_lost_case_stops(cases):
    record("old.json", {c["case"]: YES for c in cases})
    record("new.json", {**{c["case"]: YES for c in cases}, "g2": NO})
    assert gate.main(["old.json"]) == 0
    assert gate.main(["new.json", "--against", "old.json"]) == 1


def test_a_win_does_not_pay_for_a_loss(cases):
    record("old.json", {"g1": YES, "g2": NO, "g3": YES, "g4": YES})
    record("new.json", {"g1": NO, "g2": YES, "g3": YES, "g4": YES})
    assert gate.main(["new.json", "--against", "old.json"]) == 1


@pytest.mark.parametrize("answers", [{}, {"g1": YES, "g2": YES, "g3": YES}, {"g1": "  ", "g2": YES, "g3": YES, "g4": YES}])
def test_a_missing_answer_is_not_judged(cases, answers):
    record("new.json", answers)
    assert gate.main(["new.json"]) == 2


def test_an_old_recording_is_not_judged(cases):
    record("new.json", {c["case"]: YES for c in cases})
    Path("p.txt").write_text("Be Usher. Be brief.", encoding="utf-8")
    assert gate.main(["new.json"]) == 2


def test_a_prompt_edited_in_place_can_be_judged_against_the_old_answers(cases):
    record("old.json", {c["case"]: YES for c in cases})
    Path("p.txt").write_text("Be Usher. Be brief.", encoding="utf-8")
    record("new.json", {c["case"]: YES for c in cases})
    assert gate.main(["new.json", "--against", "old.json"]) == 0


def test_the_hidden_total_counts_but_its_case_is_not_printed(cases, capsys):
    record("old.json", {c["case"]: YES for c in cases})
    record("new.json", {**{c["case"]: YES for c in cases}, "g4": NO})
    assert gate.main(["new.json", "--against", "old.json"]) == 1
    assert "g4" not in capsys.readouterr().out


def test_a_judge_that_says_yes_to_everything_tells_you_nothing():
    good, bad = judge.rates([(True, True)] * 9 + [(False, True)])
    assert (good, bad) == (1.0, 0.0)
    assert judge.right_share(1.0, good, bad) is None


def test_the_share_is_worked_back():
    assert judge.right_share(0.62, 0.9, 0.8) == pytest.approx(0.6)


def test_the_live_sample_takes_from_every_day(tmp_path, monkeypatch):
    traces = [{"when": f"2027-02-{d:02d} 08:{m:02d}"} for d in (1, 2) for m in range(9)]
    assert len(live.sample(traces, 2)) == 4
    monkeypatch.chdir(tmp_path)
    Path("none.jsonl").write_text("", encoding="utf-8")
    assert live.main(["none.jsonl"]) == 2
