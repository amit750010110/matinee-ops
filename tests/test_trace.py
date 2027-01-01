"""Spans, masking and the keep rule. No data, no server: every test writes into its own folder."""
import asyncio
import json

import pytest

from evals import nightly
from src.booth import trace
from src.booth.trace import mask, reason, span


@pytest.fixture
def booth(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path / "logs" / "t.jsonl"


def test_a_child_knows_its_parent_without_being_told(booth):
    with span("request", log=booth, input="hi") as root:
        with span("search") as step:
            assert step["parent"] == root["id"]
    with pytest.raises(ZeroDivisionError):
        with span("request", log=booth):
            with span("model"):
                1 / 0
    assert trace.CURRENT.get() is None
    failed = trace.read(booth)[-1]
    assert [s["status"] for s in failed["spans"]] == ["error", "error"]
    assert all("ms" in s for s in failed["spans"])


def test_a_cancelled_request_is_an_error(booth):
    with pytest.raises(asyncio.CancelledError):
        with span("request", log=booth):
            raise asyncio.CancelledError
    assert trace.read(booth)[0]["kept"] == "error"


def test_private_details_never_reach_the_file(booth):
    with pytest.raises(ValueError):
        with span("request", log=booth, input="mail a.b@example.com or ring +44 20 7946 0101"):
            raise ValueError("card 4111 1111 1111 1111 refused")
    text = booth.read_text(encoding="utf-8")
    assert "example.com" not in text and "7946" not in text and "4111" not in text
    assert "[email]" in text and "[phone]" in text and "[card]" in text


def test_masking_reaches_into_lists_numbers_and_notes():
    found = mask({"a": ["GB00 TEST 0000 0000 0000 00", 4111111111111111], "b": "Ending. Rights: Tom Hale, t@x.co"})
    assert found == {"a": ["[bank]", "[card]"], "b": "Ending. Rights: [rights holder]"}
    assert mask(105) == 105 and mask(None) is None
    assert mask("x" * 2000).endswith(" [cut]")


def test_a_name_in_a_sentence_is_not_found():
    assert mask("Name: Ravi Menon") == "Name: Ravi Menon"          # the limit of patterns, written down


def test_errors_and_slow_requests_are_kept_and_few_of_the_rest():
    ok = {"name": "request", "status": "ok", "ms": 100}
    assert reason({"trace": "a", "spans": [{**ok, "status": "error"}]}) == ("error", 1)
    assert reason({"trace": "a", "spans": [{**ok, "ms": 6000}]}) == ("slow", 1)
    assert reason({"trace": "a", "spans": [ok, {"name": "search", "status": "ok", "ms": 2400}]}) == ("slow", 1)
    assert reason({"trace": "a", "spans": []}) == ("error", 1)
    kept = [reason({"trace": f"t{n}", "spans": [ok]}) for n in range(1000)]
    assert 60 < sum(why == "sample" for why, _ in kept) < 140
    assert {weight for why, weight in kept if why} == {10}


def test_a_log_that_cannot_be_written_does_not_break_the_request(booth, capsys):
    booth.parent.parent.joinpath("logs").write_text("a file where the folder should be", encoding="utf-8")
    with pytest.raises(ValueError):
        with span("request", log=booth):
            raise ValueError("the caller's own error, not the disk's")
    assert "trace not written" in capsys.readouterr().err


def test_old_traces_are_dropped(booth):
    booth.parent.mkdir()
    rows = [{"trace": "old", "when": "2027-01-01 10:00"}, {"trace": "new", "when": "2027-03-01 10:00"}]
    booth.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert trace.prune("2027-03-12", 30, booth) == 1
    assert [r["trace"] for r in trace.read(booth)] == ["new"]
    assert trace.prune("2027-03-12", 30, booth.parent / "missing.jsonl") == 0


def test_the_nightly_questions_leave_a_trace_when_nobody_answers(booth, monkeypatch):
    monkeypatch.setattr(nightly, "ask", lambda url, message, prompt: None)
    assert nightly.traced("http://127.0.0.1:1", "q1", "hello", {}) is None
    row = trace.read()[0]
    assert row["kept"] == "error" and row["spans"][0]["question"] == "q1"
