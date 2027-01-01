"""A prompt is a version; a dated table is read with care; the nightly questions never pass by silence."""
import datetime as dt
import json
from pathlib import Path

import pytest

from evals import nightly
from src.booth import registry, retire

DAY = dt.date(2027, 1, 1)


def row(retires, kind="date", read="2027-01-01"):
    return {"model": "m", "retires": retires, "kind": kind, "read": read}


@pytest.fixture
def booth(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("p.txt").write_text("Answer {{viewer}}.", encoding="utf-8")
    registry.register_prompt("ira", "first", "p.txt", "usher 1")
    return tmp_path


def test_a_version_keeps_its_text_when_the_file_changes(booth):
    Path("p.txt").write_text("Something else", encoding="utf-8")
    assert registry.record("usher-prompt", 1)["text"] == "Answer {{viewer}}."
    assert registry.register_prompt("ira", "second", "p.txt", "usher 1") == 2


def test_best_is_not_live(booth):
    registry.move("usher-prompt", 1, "ira", "highest score", expected=None, alias="best")
    assert registry.live("usher-prompt", "best") == 1 and registry.live("usher-prompt") is None


@pytest.mark.parametrize("values", [{}, {"viewer": None}, {"viewer": "  "}, {"viewer": "Ira", "veiwer": "x"}])
def test_a_slot_is_never_left_empty(values):
    with pytest.raises(ValueError):
        registry.fill("Answer {{viewer}}.", values)


def test_a_filled_slot():
    assert registry.fill("Answer {{ viewer }}.", {"viewer": 0}) == "Answer 0."


@pytest.mark.parametrize("line, code", [
    (row("2027-01-14"), 1), (row("2026-12-15"), 1), (row("2027-03-01"), 0), (row("", "none"), 0),
    (row("2026-10-15", "not-before"), 0), (row("2027-09-01", read="2026-09-01"), 2)])
def test_the_dated_table(line, code):
    assert retire.check([line], DAY)[1] == code


def test_an_empty_or_broken_table_judges_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert retire.main(["--today", "2027-01-01"]) == 2          # no table at all
    Path("prompts").mkdir()
    for text in ("model,provider,retires,kind,read,source\n", "model,retires,kind,read\nm,,date,2027-01-01\n"):
        Path(retire.TABLE).write_text(text, encoding="utf-8")
        assert retire.main(["--today", "2027-01-01"]) == 2


@pytest.fixture
def evals(booth):
    Path("evals").mkdir()
    Path("evals/questions.jsonl").write_text('{"id": "a", "message": "hi"}\n', encoding="utf-8")
    registry.move("usher-prompt", 1, "ira", "first", expected=None, alias="best")
    kept = '{"action": "none"}\nHello.'
    Path("today.json").write_text(json.dumps({"a": kept}), encoding="utf-8")
    assert nightly.main(["--answers", "today.json", "--record", "ira"]) == 0
    return kept


@pytest.mark.parametrize("today, code", [('{"action": "none"}\nHello.', 0), ('{"action": "none"}\nHi.', 1),
                                         ("<think>Okay", 1), ("", 2), (None, 2)])
def test_the_nightly_answers(evals, today, code):
    Path("today.json").write_text(json.dumps({"a": today}), encoding="utf-8")
    assert nightly.main(["--answers", "today.json"]) == code


def test_a_server_that_is_not_there_is_not_a_pass(evals):
    assert nightly.main(["--url", "http://127.0.0.1:9/v1"]) == 2
    assert nightly.main([]) == 2
